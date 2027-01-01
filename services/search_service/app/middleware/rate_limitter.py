
import logging
from math import ceil
from uuid import uuid4

from redis.exceptions import RedisError
from app.core.config import settings


logger = logging.getLogger(__name__)

RATE_LIMIT_SCRIPT = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
local window = 60000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[2]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return math.max(1, tonumber(oldest[2]) + window - now)
end
redis.call('ZADD', KEYS[1], now, ARGV[1])
redis.call('PEXPIRE', KEYS[1], window)
return 0
"""


class RateLimitMiddleware:
    def __init__(self, app, redis_client, key_prefix="search:rate-limit:"):
        self.app = app
        self.redis = redis_client
        self.key_prefix = key_prefix

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            scope["type"] != "http"
            or scope.get("method") == "OPTIONS"
            or not (path == "/api/v1/search" or path.startswith("/api/v1/search/"))
        ):
            return await self.app(scope, receive, send)

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        try:
            wait_ms = await self.redis.eval(
                RATE_LIMIT_SCRIPT, 1, f"{self.key_prefix}{client_ip}", uuid4().hex, settings.RATE_LIMIT_PER_MINUTE
            )
        except RedisError:
            logger.warning("Search rate-limit Redis unavailable")
            await self.reject(
                send, 503, b'{"detail":"Search temporarily unavailable. Try again shortly."}', 1
            )
            return

        if wait_ms > 0:
            await self.reject(
                send, 429,
                f'{{"detail":"Rate limit exceeded. Maximum {settings.RATE_LIMIT_PER_MINUTE} requests per minute."}}'.encode(),
                max(1, ceil(wait_ms / 1000)),
            )
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def reject(send, status, body, retry_after):
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"retry-after", str(retry_after).encode()),
            ],
        })
        await send({"type": "http.response.body", "body": body})
