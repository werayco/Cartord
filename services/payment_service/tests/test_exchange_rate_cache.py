import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

# Reuse the existing offline test environment before importing application code.
from tests.test_exchange_rates import NOW
from redis.exceptions import ConnectionError
from app.services import exchange_rate_cache
from app.services.exchange_rates import snapshot, wallet_display


class RateCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = datetime.now(timezone.utc)
        self.row = SimpleNamespace(base="USD", quote="NGN", rate=Decimal("1500.12345678"),
                                   fetched_at=self.now, source_updated_at=self.now)
        self.db = SimpleNamespace(get=AsyncMock(return_value=self.row))
        self.cache = SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock())
        patcher = patch.object(exchange_rate_cache, "rate_cache", self.cache)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_cache_hit_skips_database_and_keeps_decimal_precision(self):
        self.cache.get.return_value = json.dumps(snapshot(self.row, self.now, 24))
        result = await wallet_display(self.db, Decimal("3000"), "USD", 24)
        self.assertEqual(result["rate"], "1500.12345678")
        self.assertEqual(result["amount"], "1.9998")
        self.db.get.assert_not_awaited()
        self.cache.set.assert_not_awaited()

    async def test_miss_reads_database_and_caches_rate_only(self):
        await wallet_display(self.db, Decimal("3000"), "USD", 24)
        self.db.get.assert_awaited_once()
        args = self.cache.set.call_args
        data = json.loads(args.args[1])
        self.assertEqual(data["rate"], "1500.12345678")
        self.assertNotIn("amount", data)
        self.assertEqual(args.kwargs["ex"], 300)

    async def test_redis_read_and_write_failure_preserves_database_conversion(self):
        self.cache.get.side_effect = ConnectionError("test-only")
        self.cache.set.side_effect = ConnectionError("test-only")
        result = await wallet_display(self.db, Decimal("3000"), "USD", 24)
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["amount"], "1.9998")

    async def test_stale_corrupt_or_wrong_pair_cache_falls_back(self):
        valid = snapshot(self.row, self.now, 24)
        stale = {**valid, "source_updated_at": (self.now - timedelta(hours=25)).isoformat()}
        for raw in ["bad-json", "null", "[]", json.dumps(stale), json.dumps({**valid, "base": "EUR"}),
                    json.dumps({**valid, "rate": "NaN"}), json.dumps({**valid, "fetched_at": "2026-01-01T00:00:00"})]:
            with self.subTest(raw=raw):
                self.cache.get.return_value = raw
                self.db.get.reset_mock()
                result = await wallet_display(self.db, Decimal("3000"), "USD", 24)
                self.assertEqual(result["currency"], "USD")
                self.db.get.assert_awaited_once()

    async def test_ttl_does_not_extend_source_freshness(self):
        self.row.source_updated_at = self.now - timedelta(hours=24) + timedelta(seconds=40)
        await wallet_display(self.db, Decimal("3000"), "USD", 24)
        self.assertGreater(self.cache.set.call_args.kwargs["ex"], 0)
        self.assertLessEqual(self.cache.set.call_args.kwargs["ex"], 40)

    async def test_missing_or_stale_database_rate_is_not_cached(self):
        for row in [None, SimpleNamespace(**{**vars(self.row), "source_updated_at": self.now - timedelta(hours=25)})]:
            self.db.get.return_value = row
            result = await wallet_display(self.db, Decimal("3000"), "USD", 24)
            self.assertEqual(result["currency"], "NGN")
            self.cache.set.assert_not_awaited()

    async def test_ngn_does_not_access_rate_cache_or_database(self):
        result = await wallet_display(self.db, Decimal("3000"), "NGN", 24)
        self.assertEqual(result["amount"], "3000.00")
        self.cache.get.assert_not_awaited()
        self.db.get.assert_not_awaited()

    async def test_slow_cache_is_bounded(self):
        import asyncio
        async def slow(*args, **kwargs):
            await asyncio.sleep(10)
        self.cache.get.side_effect = slow
        with patch.object(exchange_rate_cache, "CACHE_TIMEOUT_SECONDS", 0.01):
            result = await wallet_display(self.db, Decimal("3000"), "USD", 24)
        self.assertEqual(result["currency"], "USD")
