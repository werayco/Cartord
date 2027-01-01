import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from tests import test_wallet_display
from app.services import money_display as service


class MoneyDisplayTests(unittest.IsolatedAsyncioTestCase):
    def rate(self):
        return {"available": True, "base": "USD", "quote": "NGN", "rate": "1393.18580000",
                "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}

    async def test_coffee_payment_converts_before_rendering(self):
        payment = {"payment_id": "payment", "order_id": "order", "status": "SUCCESS", "amount": "8.04"}
        with patch.object(service, "preferred_currency", new=AsyncMock(return_value="USD")):
            result = await service.payment_display(payment, "user", AsyncMock(return_value=self.rate()))
        self.assertEqual(result["amount"], "0.0058")
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(payment["amount"], "8.04")
        self.assertIn("USD 0.0058", service.payment_status_text(result))
        self.assertNotIn("USD 8.04", service.payment_status_text(result))

    async def test_invalid_rates_fall_back_to_labelled_ngn(self):
        for info in [{"error": True}, {**self.rate(), "rate": "0"},
                     {**self.rate(), "rate": "NaN"}, {**self.rate(), "rate": "-1"},
                     {**self.rate(), "base": "NGN"},
                     {**self.rate(), "expires_at": "2000-01-01T00:00:00+00:00"}]:
            with self.subTest(info=info), patch.object(service, "preferred_currency", new=AsyncMock(return_value="USD")):
                result = await service.payment_display({"amount": "8.04"}, "user", AsyncMock(return_value=info))
            self.assertEqual((result["amount"], result["currency"]), ("8.04", "NGN"))

    async def test_ngn_skips_rate_fetch(self):
        call = AsyncMock()
        with patch.object(service, "preferred_currency", new=AsyncMock(return_value="NGN")):
            self.assertEqual(await service.display_rate("user", call), ("NGN", Decimal("1")))
        call.assert_not_awaited()

    async def test_timeout_falls_back_to_ngn(self):
        with patch.object(service, "preferred_currency", new=AsyncMock(return_value="USD")):
            result = await service.display_rate("user", AsyncMock(side_effect=TimeoutError))
        self.assertEqual(result, ("NGN", Decimal("1")))

    async def test_error_response_does_not_fetch_currency(self):
        error = {"error": True, "status": 404}
        with patch.object(service, "preferred_currency", new=AsyncMock()) as preference:
            self.assertEqual(await service.payment_display(error, "user", AsyncMock()), error)
        preference.assert_not_awaited()

    def test_rounding_and_invalid_amounts(self):
        self.assertEqual(service.converted_amount("1.00005", Decimal("1")), "1.0001")
        for value in (None, "NaN", "Infinity", "-1"):
            self.assertIsNone(service.converted_amount(value, Decimal("1")))
