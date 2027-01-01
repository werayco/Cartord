import os
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from redis.exceptions import ConnectionError

for key, value in {
    "AI_DATABASE_URL": "postgresql+asyncpg://localhost/test", "REDIS_HOST": "localhost", "REDIS_PORT": "6379",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092", "JWT_PRIVATE_KEY": "test-only",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317", "AUTH_DELEGATION_SECRET": "test-only",
    "PAYMENT_BASE_URL": "http://payment:9005/api/v1",
}.items():
    os.environ.setdefault(key, value)

from app.services import wallet_display as service


class WalletDisplayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = str(uuid4())
        self.get = AsyncMock(return_value=None)
        self.set = AsyncMock()
        for name, mock in [("get", self.get), ("set", self.set)]:
            patcher = patch.object(service.redis_client, name, mock)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.wallet = {"current_balance": "100000.00", "display": {"amount": "71.7800", "currency": "USD"}}

    async def test_miss_reads_preferences_caches_currency_and_requests_display(self):
        call = AsyncMock(side_effect=[{"currency": "USD"}, self.wallet])
        result = await service.fetch_wallet_display(self.user, call)
        self.assertEqual(result, {"amount": "71.7800", "currency": "USD"})
        self.assertTrue(call.call_args_list[0].args[1].endswith('/api/v1/auth/buyer/preferences'))
        self.assertEqual(call.call_args_list[0].args[2:], (self.user, "users:read"))
        self.assertEqual(call.call_args.kwargs['params'], {"display_currency": "USD"})
        self.set.assert_awaited_once_with(f"cartord:user:display-currency:v1:{self.user}", "USD", ex=300)
        self.assertEqual(service.wallet_balance_message(result), "Your wallet balance is USD 71.7800.")

    async def test_hit_skips_preferences_and_separates_users(self):
        self.get.return_value = "USD"
        call = AsyncMock(return_value=self.wallet)
        await service.fetch_wallet_display(self.user, call)
        call.assert_awaited_once()
        self.assertEqual(call.call_args.args[3], "wallet:read")
        other = str(uuid4())
        await service.fetch_wallet_display(other, call)
        self.assertNotEqual(self.get.call_args_list[0].args[0], self.get.call_args_list[1].args[0])
        self.set.assert_not_awaited()

    async def test_redis_failure_does_not_block_preferences_or_wallet(self):
        self.get.side_effect = ConnectionError("test-only")
        self.set.side_effect = ConnectionError("test-only")
        result = await service.fetch_wallet_display(self.user, AsyncMock(side_effect=[{"currency": "USD"}, self.wallet]))
        self.assertEqual(result["currency"], "USD")

    async def test_auth_failure_uses_ngn_without_caching_failure(self):
        call = AsyncMock(side_effect=[{"error": True}, {"display": {"amount": "100000.00", "currency": "NGN"}}])
        result = await service.fetch_wallet_display(self.user, call)
        self.assertEqual(result["currency"], "NGN")
        self.assertEqual(call.call_args.kwargs['params'], {"display_currency": "NGN"})
        self.set.assert_not_awaited()

    async def test_empty_preference_defaults_to_ngn(self):
        call = AsyncMock(return_value={"currency": ""})
        self.assertEqual(await service.preferred_currency(self.user, call), "NGN")

    async def test_payment_fallback_is_not_mislabeled_usd(self):
        self.get.return_value = "USD"
        result = await service.fetch_wallet_display(self.user, AsyncMock(return_value={
            "display": {"amount": "100000.00", "currency": "NGN"}}))
        self.assertEqual(service.wallet_balance_message(result), "Your wallet balance is NGN 100,000.00.")

    async def test_payment_failure_and_invalid_amount_are_not_invented(self):
        self.get.return_value = "USD"
        for response in [{"error": True}, {"display": {"amount": "NaN", "currency": "USD"}}]:
            result = await service.fetch_wallet_display(self.user, AsyncMock(return_value=response))
            self.assertIn("error", result)

    async def test_old_payment_response_is_explicitly_ngn(self):
        self.get.return_value = "USD"
        result = await service.fetch_wallet_display(self.user, AsyncMock(return_value={"current_balance": "100000.00"}))
        self.assertEqual(result, {"amount": "100000.00", "currency": "NGN"})
