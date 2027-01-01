from functools import partial
from redis.exceptions import RedisError
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    @staticmethod
    def wrap(app, redis_client, key_prefix="rate-limit:counter:", exclude_paths=()):
        return partial(
            RateLimitMiddleware.handle,
            app=app, redis_client=redis_client, key_prefix=key_prefix,
            exclude_paths=frozenset(exclude_paths),
        )

    @staticmethod
    async def handle(scope, receive, send, *, app, redis_client, key_prefix, exclude_paths):
        path = scope.get("path", "")
        if (
            scope["type"] != "http"
            or scope.get("method") == "OPTIONS"
            or path in exclude_paths
        ):
            return await app(scope, receive, send)

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        try:
            key = f"{key_prefix}{client_ip}"
            async with redis_client.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, 60, nx=True)
                pipe.ttl(key)
                count, _, ttl = await pipe.execute()
        except RedisError:
            logger.warning("Rate-limit Redis unavailable")
            await RateLimitMiddleware.reject(
                send, 503, b'{"detail":"Service temporarily unavailable. Try again shortly."}', 1
            )
            return

        if count > settings.RATE_LIMIT_PER_MINUTE:
            await RateLimitMiddleware.reject(
                send, 429,
                f'{{"detail":"Rate limit exceeded. Maximum {settings.RATE_LIMIT_PER_MINUTE} requests per minute."}}'.encode(),
                max(1, ttl),
            )
            return

        await app(scope, receive, send)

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
