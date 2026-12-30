"""Run from services/payment_service: python -m unittest tests.test_cart_payment."""
import os
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

for key, value in {
    "PAYMENT_DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092", "JWT_PRIVATE_KEY": "test",
    "SERVICE_SHARED_KEY": "test", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
}.items():
    os.environ.setdefault(key, value)

from app.controllers.payment_controller import PaymentProcessorController as Processor
from app.models import Payment, OutboxEvent


class CartPaymentTests(unittest.IsolatedAsyncioTestCase):
    async def run_payment(self, balance, existing=None, legacy=False):
        self.rows = []
        self.wallet = SimpleNamespace(current_balance=Decimal(balance))
        db = MagicMock()
        first = MagicMock(); first.scalar_one_or_none.return_value = existing
        second = MagicMock(); second.scalar_one_or_none.return_value = self.wallet
        db.execute = AsyncMock(side_effect=[first, second])
        db.add.side_effect = self.rows.append
        db.flush = AsyncMock()
        db.commit = AsyncMock()
        db.rollback = AsyncMock()
        event = {"order_id": str(uuid4()), "customer_id": str(uuid4()), "email": "test@example.com", "sku": None,
                 "order_items": [{"sku": "A", "item_quantity": 2, "item_amount": "20.1", "seller_id": "seller-a"},
                                 {"sku": "B", "item_quantity": 1, "item_amount": "10.2", "seller_id": "seller-b"}]}
        if legacy:
            event.pop("order_items")
            event.update(sku="A", quantity=3, unit_price="10.1", seller_id="seller-a")
        else:
            event.update(payment_id=str(uuid4()), customer_name="Ray")
        self.event = event
        with patch.object(Processor, "increase_seller_wallet", new=AsyncMock()) as credit:
            await Processor.process_payment(event, db)
        return credit, db

    async def test_one_debit_and_both_sellers_credited(self):
        credit, db = await self.run_payment("100")
        self.assertEqual(self.wallet.current_balance, Decimal("69.7"))
        self.assertEqual(credit.await_count, 2)
        self.assertEqual(len([r for r in self.rows if isinstance(r, Payment)]), 1)
        self.assertEqual([r for r in self.rows if isinstance(r, OutboxEvent)][0].event_type, "payment.succeeded")
        db.commit.assert_awaited_once()
        payment = next(r for r in self.rows if isinstance(r, Payment))
        receipt = next(r for r in self.rows if isinstance(r, OutboxEvent)).payload
        self.assertEqual(str(payment.id), self.event["payment_id"])
        self.assertEqual(receipt["payment_id"], self.event["payment_id"])
        self.assertEqual(receipt["customer_name"], "Ray")
        self.assertEqual(receipt["order_items"], self.event["order_items"])

    async def test_insufficient_balance_credits_no_sellers(self):
        credit, _ = await self.run_payment("10")
        self.assertEqual(self.wallet.current_balance, Decimal("10"))
        credit.assert_not_awaited()
        self.assertEqual([r for r in self.rows if isinstance(r, OutboxEvent)][0].event_type, "payment.failed")

    async def test_duplicate_event_does_not_debit_again(self):
        credit, db = await self.run_payment("100", existing=object())
        self.assertEqual(self.wallet.current_balance, Decimal("100"))
        credit.assert_not_awaited()
        db.commit.assert_not_awaited()

    async def test_legacy_single_item_event_still_supported(self):
        credit, _ = await self.run_payment("100", legacy=True)
        self.assertEqual(self.wallet.current_balance, Decimal("69.7"))
        credit.assert_awaited_once()
