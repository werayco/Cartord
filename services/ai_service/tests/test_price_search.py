import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from tests import test_wallet_display  # Offline settings only; no models.
from app.services.price_search import search_price_range


class PriceSearchTests(unittest.IsolatedAsyncioTestCase):
    def rate(self):
        return {"available": True, "base": "USD", "quote": "NGN", "rate": "1393.18580000",
                "expires_at": (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}

    async def test_usd_budget_converts_before_search_and_returns_usd_price(self):
        call = AsyncMock(side_effect=[self.rate(), {"response": [{"sku": "A", "unit_price": "620.77"}]}])
        result = await search_price_range(Decimal("35.89"), Decimal("1.01"), "USD", "shirt", "user", call)
        params = call.call_args.kwargs["params"]
        self.assertEqual(params["max_price"], "50001.43")
        self.assertEqual(params["min_price"], "1407.12")
        self.assertEqual(params["query"], "shirt")
        self.assertTrue(call.call_args_list[0].args[1].endswith('/exchange-rates'))
        self.assertEqual(result["products"][0]["display_price"], "0.4456")
        self.assertEqual(result["products"][0]["display_currency"], "USD")
        self.assertEqual(result["products"][0]["unit_price"], "620.77")

    async def test_ngn_does_not_fetch_exchange_rate(self):
        call = AsyncMock(return_value={"response": []})
        result = await search_price_range(Decimal("50000"), Decimal("0"), "NGN", None, "user", call)
        call.assert_awaited_once()
        self.assertEqual(call.call_args.kwargs["params"]["max_price"], "50000.00")
        self.assertEqual(result["currency"], "NGN")

    async def test_missing_currency_uses_preference(self):
        with patch('app.services.price_search.preferred_currency', new=AsyncMock(return_value="USD")) as preference:
            call = AsyncMock(side_effect=[self.rate(), {"response": []}])
            result = await search_price_range(Decimal("10"), Decimal("0"), None, None, "user", call)
        preference.assert_awaited_once_with("user", call)
        self.assertEqual(result["currency"], "USD")

    async def test_invalid_or_expired_rate_never_searches_with_usd_as_ngn(self):
        for info in [{"error": True}, {**self.rate(), "available": False},
                     {**self.rate(), "expires_at": "2000-01-01T00:00:00+00:00"},
                     {**self.rate(), "rate": "NaN"}, {**self.rate(), "rate": "0"},
                     {**self.rate(), "base": "NGN"}]:
            call = AsyncMock(return_value=info)
            result = await search_price_range(Decimal("35.89"), Decimal("0"), "USD", None, "user", call)
            self.assertIn("error", result)
            call.assert_awaited_once()

    async def test_invalid_budgets_and_unsupported_currency_make_no_calls(self):
        for maximum, minimum, currency in [("NaN", "0", "USD"), ("10", "11", "USD"), ("-1", "0", "NGN"), ("10", "0", "EUR")]:
            call = AsyncMock()
            result = await search_price_range(Decimal(maximum), Decimal(minimum), currency, None, "user", call)
            self.assertIn("error", result)
            call.assert_not_awaited()
