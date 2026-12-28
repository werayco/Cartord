import asyncio
import os
import unittest
from unittest.mock import AsyncMock
from uuid import uuid4

from redis.asyncio import Redis
from redis.exceptions import ConnectionError

from app.middleware.rate_limitter import RateLimitMiddleware


async def endpoint(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def request(middleware, ip="127.0.0.1", path="/api/v1/search/items", method="GET"):
    messages = []

    async def send(message):
        messages.append(message)

    await middleware(
        {"type": "http", "path": path, "method": method, "client": (ip, 1234)},
        None, send,
    )
    return messages[0]


class RateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_after_rounds_up_to_seconds(self):
        client = AsyncMock()
        client.eval.return_value = 1001
        response = await request(RateLimitMiddleware(endpoint, client))
        self.assertEqual(response["status"], 429)
        self.assertEqual(dict(response["headers"])[b"retry-after"], b"2")

    async def test_redis_outage_returns_503(self):
        client = AsyncMock()
        client.eval.side_effect = ConnectionError("Redis unavailable")
        with self.assertLogs("app.middleware.rate_limitter", level="WARNING"):
            response = await request(RateLimitMiddleware(endpoint, client))
        self.assertEqual(response["status"], 503)

    async def test_health_metrics_and_preflight_do_not_call_redis(self):
        client = AsyncMock()
        middleware = RateLimitMiddleware(endpoint, client)
        for path in ("/api/v1/health", "/api/v1/metrics"):
            self.assertEqual((await request(middleware, path=path))["status"], 200)
        self.assertEqual((await request(middleware, method="OPTIONS"))["status"], 200)
        client.eval.assert_not_called()


@unittest.skipUnless(os.environ.get("REDIS_TEST_URL"), "Set REDIS_TEST_URL for Redis integration tests")
class RedisRateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.redis = Redis.from_url(os.environ["REDIS_TEST_URL"], decode_responses=True)
        self.other_redis = Redis.from_url(os.environ["REDIS_TEST_URL"], decode_responses=True)
        self.prefix = f"test:search:rate-limit:{uuid4().hex}:"
        self.middleware = RateLimitMiddleware(endpoint, self.redis, self.prefix)
        self.other_worker = RateLimitMiddleware(endpoint, self.other_redis, self.prefix)

    async def asyncTearDown(self):
        # Delete only this test's uniquely namespaced keys; never flush shared Redis.
        async for key in self.redis.scan_iter(match=f"{self.prefix}*"):
            await self.redis.delete(key)
        await self.redis.aclose()
        await self.other_redis.aclose()

    async def test_sixteenth_request_rejected_across_routes_and_workers(self):
        for _ in range(15):
            self.assertEqual((await request(self.middleware))["status"], 200)
        response = await request(self.other_worker, path="/api/v1/search/items/all")
        self.assertEqual(response["status"], 429)
        self.assertTrue(1 <= int(dict(response["headers"])[b"retry-after"]) <= 60)
        self.assertEqual((await request(self.other_worker, ip="127.0.0.2"))["status"], 200)

    async def test_concurrent_workers_allow_exactly_fifteen(self):
        responses = await asyncio.gather(*(
            request(self.middleware if i % 2 else self.other_worker)
            for i in range(30)
        ))
        self.assertEqual(sum(r["status"] == 200 for r in responses), 15)
        self.assertEqual(sum(r["status"] == 429 for r in responses), 15)

    async def test_expired_slot_is_released_without_resetting_recent_requests(self):
        key = f"{self.prefix}127.0.0.1"
        seconds, micros = await self.redis.time()
        now = seconds * 1000 + micros // 1000
        await self.redis.zadd(key, {"old": now - 60000, **{f"new{i}": now for i in range(14)}})
        self.assertEqual((await request(self.middleware))["status"], 200)
        self.assertEqual((await request(self.other_worker))["status"], 429)

    async def test_keys_expire_and_rejections_do_not_extend_ttl(self):
        for _ in range(15):
            await request(self.middleware)
        key = f"{self.prefix}127.0.0.1"
        ttl = await self.redis.pttl(key)
        self.assertTrue(0 < ttl <= 60000)
        await request(self.other_worker)
        self.assertLessEqual(await self.redis.pttl(key), ttl)
