import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

for key, value in {
    "AUTH_DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
    "REDIS_HOST": "localhost", "REDIS_PORT": "6379", "JWT_PRIVATE_KEY": "test",
    "ACCESS_TOKEN_EXPIRE_MINUTES": "30", "REFRESH_TOKEN_EXPIRE_DAYS": "7",
    "ADMIN_COUNT": "1", "ADMIN_NAME": "Test", "ADMIN_PASSWORD": "test",
    "ADMIN_EMAIL": "test@example.com", "ADMIN_USERNAME": "test",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
    "PAYMENT_BASE_URL": "http://payment:9005/api/v1", "SERVICE_SHARED_KEY": "test",
}.items():
    os.environ.setdefault(key, value)

from redis.exceptions import ConnectionError
from app.core import utils as lookup


class RecipientLookupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sender = uuid4()
        self.person = SimpleNamespace(id=uuid4(), name="Ray", username="ray", email="ray@example.com")
        self.row = {"id": str(self.person.id), "name": "Ray", "full_name": "Ray",
                    "username": "ray", "email": "ray@example.com"}
        result = MagicMock()
        result.scalars.return_value.all.return_value = [self.person]
        self.db = SimpleNamespace(execute=AsyncMock(return_value=result))
        self.cache = AsyncMock()
        self.cache.get.side_effect = ["2", None]
        patcher = patch.object(lookup, "recipient_cache", self.cache)
        patcher.start(); self.addCleanup(patcher.stop)

    async def test_hit_does_not_query_recipient_database(self):
        self.cache.get.side_effect = ["2", json.dumps([self.row])]
        self.assertEqual(await lookup.find_recipients(" Ray ", self.sender, self.db), [self.row])
        self.db.execute.assert_not_awaited()

    async def test_miss_queries_database_and_caches_result(self):
        self.assertEqual(await lookup.find_recipients("ray", self.sender, self.db), [self.row])
        self.db.execute.assert_awaited_once()
        key, ttl, content = self.cache.setex.call_args.args
        self.assertIn(str(self.sender), key)
        self.assertEqual(ttl, 60)
        self.assertEqual(json.loads(content), [self.row])

    async def test_empty_cached_result_is_a_hit(self):
        self.cache.get.side_effect = ["2", "[]"]
        self.assertEqual(await lookup.find_recipients("unknown", self.sender, self.db), [])
        self.db.execute.assert_not_awaited()

    async def test_redis_outage_falls_back_to_database(self):
        self.cache.get.side_effect = ConnectionError("offline")
        self.assertEqual(await lookup.find_recipients("ray", self.sender, self.db), [self.row])
        self.db.execute.assert_awaited_once()

    async def test_corrupt_cache_and_self_match_are_not_returned(self):
        for content in ("not json", json.dumps([dict(self.row, id=str(self.sender))])):
            self.cache.get.side_effect = ["2", content]
            self.assertEqual(await lookup.find_recipients("ray", self.sender, self.db), [self.row])
        self.assertEqual(self.db.execute.await_count, 2)

    async def test_cache_write_failure_does_not_fail_lookup(self):
        self.cache.setex.side_effect = ConnectionError("offline")
        self.assertEqual(await lookup.find_recipients("ray", self.sender, self.db), [self.row])

    async def test_profile_change_invalidates_cache_generation(self):
        await lookup.invalidate_recipient_cache()
        self.cache.incr.assert_awaited_once_with(lookup.RECIPIENT_CACHE_VERSION_KEY)
        self.cache.incr.side_effect = ConnectionError("offline")
        await lookup.invalidate_recipient_cache()
