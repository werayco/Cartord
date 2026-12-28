import os
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

for key, value in {
    "PAYMENT_DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092", "JWT_PRIVATE_KEY": "test",
    "SERVICE_SHARED_KEY": "test", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
}.items():
    os.environ.setdefault(key, value)

from fastapi import FastAPI
from app.controllers.payment_controller import PaymentProcessorController
from app.routers.payment_router import router


class TransferHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def history(self, rows, limit=20, offset=0):
        self.sender = str(uuid4())
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        self.db = SimpleNamespace(execute=AsyncMock(return_value=result))
        return await PaymentProcessorController.get_transfer_history(
            self.db, {"id": self.sender}, limit, offset)

    def row(self, status="completed"):
        return SimpleNamespace(id=uuid4(), status=status, amount=Decimal("12.34"),
            recipient_name="Ada Example",
            recipient_id=uuid4(), created_at=datetime(2026, 12, 27, tzinfo=timezone.utc),
            otp_hash="private", otp_attempts=2, idempotency_key="private")

    async def test_history_is_sender_scoped_and_newest_first(self):
        await self.history([self.row()], offset=20)
        statement = self.db.execute.call_args.args[0].compile()
        self.assertIn("wallet_transfers.sender_id =", str(statement))
        self.assertIn(self.sender, statement.params.values())
        self.assertIn("ORDER BY wallet_transfers.created_at DESC, wallet_transfers.id DESC", str(statement))
        self.assertIn(20, statement.params.values())
        self.assertIn(21, statement.params.values())

    async def test_pagination_and_public_fields(self):
        first = self.row("failed")
        result = await self.history([first, self.row()], limit=1)
        self.assertTrue(result["has_more"])
        self.assertEqual(len(result["transfers"]), 1)
        self.assertEqual(result["transfers"][0], {
            "id": str(first.id), "status": "failed", "amount": "12.34",
            "recipient_name": "Ada Example", "created_at": first.created_at.isoformat(),
        })

    async def test_empty_history(self):
        self.assertEqual(await self.history([]), {
            "transfers": [], "limit": 20, "offset": 0, "has_more": False,
        })

    def test_endpoint_has_bounded_pagination(self):
        app = FastAPI()
        app.include_router(router)
        endpoint = app.openapi()["paths"]["/api/v1/wallets/transfers"]["get"]
        params = {p["name"]: p["schema"] for p in endpoint["parameters"]}
        self.assertEqual(params["limit"]["maximum"], 100)
        self.assertEqual(params["limit"]["minimum"], 1)
        self.assertEqual(params["offset"]["minimum"], 0)
        self.assertTrue(endpoint["security"])
