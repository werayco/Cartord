"""Offline tests: provider calls and database sessions are mocked."""
import asyncio
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

for key, value in {
    "PAYMENT_DATABASE_URL": "postgresql+asyncpg://localhost/test",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092", "JWT_PRIVATE_KEY": "test-only",
    "SERVICE_SHARED_KEY": "test-only", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
}.items():
    os.environ.setdefault(key, value)

from app.services.exchange_rates import RateError, check_jump, convert_ngn, fetch_payload, save_rate, snapshot, validate_rate

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)


def payload(rate="1500.12345678", updated=NOW):
    return {"result": "success", "base_code": "USD", "conversion_rates": {"NGN": Decimal(rate)},
            "time_last_update_unix": int(updated.timestamp())}


class ConversionTests(unittest.TestCase):
    def test_direction_precision_and_rounding(self):
        result = convert_ngn(Decimal("3000.01"), "USD", Decimal("1500"))
        self.assertEqual(result, {"ngn_amount": "3000.01", "currency": "USD", "amount": "2.0000"})
        self.assertEqual(convert_ngn(Decimal("1.005"), "NGN", None)["amount"], "1.01")
        self.assertEqual(convert_ngn(Decimal("99999999999999.99"), "USD", Decimal("1"))["amount"], "99999999999999.9900")

    def test_fallbacks(self):
        for currency, rate in [("", Decimal("1500")), ("EUR", Decimal("1500")), ("USD", None)]:
            self.assertEqual(convert_ngn(Decimal("10"), currency, rate)["currency"], "NGN")

    def test_rate_validation(self):
        self.assertEqual(validate_rate(payload(), NOW, 24)[0], Decimal("1500.12345678"))
        for value in ["0", "-1", "NaN", "Infinity", "10000000000", "0.000000001"]:
            with self.subTest(value=value), self.assertRaises(RateError):
                validate_rate(payload(value), NOW, 24)
        for change in [{"base_code": "NGN"}, {"result": "error"}, {"time_last_update_unix": 0},
                       {"time_last_update_unix": int((NOW + timedelta(hours=1)).timestamp())}]:
            with self.subTest(change=change), self.assertRaises(RateError):
                validate_rate({**payload(), **change}, NOW, 24)

    def test_jump_limit_both_directions(self):
        check_jump(Decimal("1200"), Decimal("1000"), Decimal("0.20"))
        check_jump(Decimal("1500"), None, Decimal("0.20"))
        for value in ["1200.01", "799.99"]:
            with self.assertRaises(RateError):
                check_jump(Decimal(value), Decimal("1000"), Decimal("0.20"))

    def test_stale_source_cannot_be_refreshed_by_polling(self):
        row = SimpleNamespace(base="USD", quote="NGN", rate=Decimal("1500"),
                              fetched_at=NOW, source_updated_at=NOW - timedelta(hours=25))
        self.assertFalse(snapshot(row, NOW, 24)["available"])
        row.source_updated_at = NOW - timedelta(hours=24)
        self.assertTrue(snapshot(row, NOW, 24)["available"])
        self.assertFalse(snapshot(row, NOW + timedelta(seconds=1), 24)["available"])
        self.assertFalse(snapshot(None, NOW, 24)["available"])


class FetchTests(unittest.IsolatedAsyncioTestCase):
    def session(self, statuses):
        client = MagicMock()
        responses = []
        for status in statuses:
            response = MagicMock(status=status)
            response.content.read = AsyncMock(side_effect=[b'{"result":"success","base_code":"USD",', b'"conversion_rates":{"NGN":1500.12345678}}', b''])
            context = MagicMock()
            context.__aenter__ = AsyncMock(return_value=response)
            context.__aexit__ = AsyncMock(return_value=False)
            responses.append(context)
        client.get.side_effect = responses
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=client)
        context.__aexit__ = AsyncMock(return_value=False)
        return context, client

    async def test_retry_then_decimal_parse(self):
        context, client = self.session([503, 200])
        with patch("app.services.exchange_rates.aiohttp.ClientSession", return_value=context), patch("app.services.exchange_rates.asyncio.sleep", new=AsyncMock()):
            result = await fetch_payload("test-only")
        self.assertEqual(result["conversion_rates"]["NGN"], Decimal("1500.12345678"))
        self.assertEqual(client.get.call_count, 2)

    async def test_bounded_retries_and_permanent_failure(self):
        for statuses in [[429, 429, 429], [401]]:
            context, client = self.session(statuses)
            with patch("app.services.exchange_rates.aiohttp.ClientSession", return_value=context), patch("app.services.exchange_rates.asyncio.sleep", new=AsyncMock()):
                with self.assertRaises(RateError):
                    await fetch_payload("test-only")
            self.assertEqual(client.get.call_count, len(statuses))

    async def test_rejected_jump_does_not_mutate_previous(self):
        row = SimpleNamespace(rate=Decimal("1000"), source_updated_at=NOW, fetched_at=NOW)
        db = MagicMock()
        db.begin.return_value.__aenter__ = AsyncMock()
        db.begin.return_value.__aexit__ = AsyncMock(return_value=False)
        db.execute = AsyncMock()
        db.get = AsyncMock(return_value=row)
        with self.assertRaises(RateError):
            await save_rate(db, Decimal("2000"), NOW, NOW, Decimal("0.20"))
        self.assertEqual(row.rate, Decimal("1000"))
        db.add.assert_not_called()

    async def test_success_creates_only_a_rate_record(self):
        db = MagicMock()
        db.begin.return_value.__aenter__ = AsyncMock()
        db.begin.return_value.__aexit__ = AsyncMock(return_value=False)
        db.execute = AsyncMock()
        db.get = AsyncMock(return_value=None)
        await save_rate(db, Decimal("1500"), NOW, NOW, Decimal("0.20"))
        row = db.add.call_args.args[0]
        self.assertEqual((row.base, row.quote, row.rate), ("USD", "NGN", Decimal("1500")))


class JobTests(unittest.TestCase):
    def test_failure_exit_and_no_secret_logging(self):
        from app.jobs.fetch_exchange_rates import main
        with patch("app.jobs.fetch_exchange_rates.run", new=AsyncMock(side_effect=RuntimeError("DO_NOT_LOG"))):
            with self.assertLogs("app.jobs.fetch_exchange_rates", level="ERROR") as logs:
                self.assertEqual(main(), 1)
        self.assertNotIn("DO_NOT_LOG", "".join(logs.output))

    def test_compose_scheduler_waits_after_failure(self):
        from app.jobs.rate_fetcher import main
        with patch("app.jobs.rate_fetcher.subprocess.run", return_value=SimpleNamespace(returncode=1)), patch("app.jobs.rate_fetcher.time.sleep", side_effect=KeyboardInterrupt) as sleep:
            with self.assertRaises(KeyboardInterrupt):
                main()
            self.assertGreater(sleep.call_args.args[0], 3500)


class RateApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from fastapi import FastAPI
        from app.routers.exchange_rates import router, get_db, get_current_user
        self.db = SimpleNamespace(get=AsyncMock(return_value=None))
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: {"id": "test-only"}
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_missing_rate_is_ngn_only(self):
        response = await self.client.post("/api/v1/exchange-rates/convert", json={"amount_ngn": "3000.01", "currency": "USD"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["amount"], "3000.01")
        self.assertEqual(response.json()["currency"], "NGN")
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_live_rate_and_decimal_serialization(self):
        now = datetime.now(timezone.utc)
        self.db.get.return_value = SimpleNamespace(base="USD", quote="NGN", rate=Decimal("1500.00000000"),
                                                  fetched_at=now, source_updated_at=now)
        response = await self.client.get("/api/v1/exchange-rates")
        self.assertEqual(response.json()["rate"], "1500.00000000")
        response = await self.client.post("/api/v1/exchange-rates/convert", json={"amount_ngn": "3000.01", "currency": "USD"})
        self.assertEqual(response.json()["amount"], "2.0000")
        self.assertEqual(response.json()["ngn_amount"], "3000.01")

    async def test_reject_invalid_amounts(self):
        for amount in ["NaN", "Infinity", "-1", "1.001"]:
            response = await self.client.post("/api/v1/exchange-rates/convert", json={"amount_ngn": amount})
            self.assertEqual(response.status_code, 422)


class BuyerWalletApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.services import exchange_rate_cache
        cache = SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock())
        patcher = patch.object(exchange_rate_cache, "rate_cache", cache)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_wallet_display_preserves_ngn_and_validates_currency(self):
        import httpx
        from fastapi import FastAPI
        from app.routers.payment_router import router, get_db, get_current_user
        now = datetime.now(timezone.utc)
        wallet = SimpleNamespace(initial_amount=Decimal("3000.01"), current_balance=Decimal("3000.01"))
        result = MagicMock()
        result.scalar_one_or_none.return_value = wallet
        db = SimpleNamespace(execute=AsyncMock(return_value=result), get=AsyncMock(return_value=None))
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: {"id": "00000000-0000-0000-0000-000000000001", "role": "buyer"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/wallets/buyer")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["display"]["currency"], "NGN")
            db.get.assert_not_called()
            row = SimpleNamespace(base="USD", quote="NGN", rate=Decimal("1500"), fetched_at=now, source_updated_at=now)
            db.get.return_value = row
            response = await client.get("/api/v1/wallets/buyers?display_currency=USD")
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["current_balance"], "3000.01")
            self.assertEqual(body["currency"], "NGN")
            self.assertEqual(body["display"]["amount"], "2.0000")
            self.assertTrue(body["display"]["approximate"])
            for stale in [None, SimpleNamespace(**{**vars(row), "source_updated_at": now - timedelta(hours=25)})]:
                db.get.return_value = stale
                response = await client.get("/api/v1/wallets/buyer?display_currency=USD")
                self.assertEqual(response.json()["display"]["currency"], "NGN")
                self.assertEqual(response.json()["display"]["amount"], "3000.01")
            self.assertEqual((await client.get("/api/v1/wallets/buyer?display_currency=EUR")).status_code, 422)
            app.dependency_overrides[get_current_user] = lambda: {"role": "seller"}
            self.assertEqual((await client.get("/api/v1/wallets/buyer")).status_code, 403)
        self.assertEqual(wallet.current_balance, Decimal("3000.01"))
