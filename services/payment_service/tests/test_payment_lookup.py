import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from tests import test_transfer_history  # Test environment defaults.
from fastapi import FastAPI, HTTPException
from app.controllers.payment_controller import PaymentProcessorController as Controller
from app.core.schemas import PaymentStatus
from app.routers.payment_router import router


class LookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_payment_is_owner_scoped_and_returns_public_details(self):
        owner, payment_id = uuid4(), uuid4()
        row = SimpleNamespace(id=payment_id, order_id=uuid4(), status=PaymentStatus.SUCCEEDED,
                              subtotal=Decimal("119.21"), created_at=datetime.now(timezone.utc))
        result = MagicMock()
        result.scalar_one_or_none.return_value = row
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        response = await Controller.get_payment_status(payment_id, db, {"id": owner})
        query = db.execute.call_args.args[0].compile()
        self.assertIn("payment.customer_id =", str(query))
        self.assertIn(owner, query.params.values())
        self.assertIn(payment_id, query.params.values())
        self.assertEqual(response, {"payment_id": str(payment_id), "order_id": str(row.order_id),
            "status": "SUCCESS", "amount": "119.21", "created_at": row.created_at.isoformat()})

    async def test_missing_or_inaccessible_records_return_404(self):
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        for method in (Controller.get_payment_status, Controller.get_transfer_status):
            with self.subTest(method=method.__name__), self.assertRaises(HTTPException) as error:
                await method(uuid4(), db, {"id": uuid4()})
            self.assertEqual(error.exception.status_code, 404)

    async def test_transfer_lookup_is_sender_scoped(self):
        sender, transfer_id = uuid4(), uuid4()
        row = SimpleNamespace(id=transfer_id, status="completed", amount=Decimal("1000"), recipient_id=uuid4(),
                              recipient_name="Ada Example", created_at=datetime.now(timezone.utc))
        result = MagicMock()
        result.scalar_one_or_none.return_value = row
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        response = await Controller.get_transfer_status(transfer_id, db, {"id": sender})
        query = db.execute.call_args.args[0].compile()
        self.assertIn("wallet_transfers.sender_id =", str(query))
        self.assertIn(sender, query.params.values())
        self.assertEqual(response["status"], "completed")
        self.assertEqual(set(response), {"id", "status", "amount", "recipient_name", "created_at"})
        self.assertEqual(response["recipient_name"], "Ada Example")
        self.assertEqual(response["created_at"], row.created_at.isoformat())
        self.assertNotIn(str(row.recipient_id), str(response))

    async def test_transfer_names_are_read_only_from_stored_record(self):
        row = SimpleNamespace(id=uuid4(), status="completed", amount=Decimal("100.00"), recipient_id=uuid4(),
                              recipient_name=None, created_at=datetime.now(timezone.utc))
        result = MagicMock()
        result.scalar_one_or_none.return_value = row
        db = SimpleNamespace(execute=AsyncMock(return_value=result))
        for name in ("Ada Example", None):
            row.recipient_name = name
            with patch("aiohttp.ClientSession") as client:
                response = await Controller.get_transfer_status(row.id, db, {"id": uuid4()})
                self.assertEqual(response["recipient_name"], name)
                self.assertNotIn("recipient_id", response)
                client.assert_not_called()

    def test_payment_endpoint_requires_auth_and_uuid(self):
        app = FastAPI()
        app.include_router(router)
        endpoint = app.openapi()["paths"]["/api/v1/wallets/payments/{payment_id}"]["get"]
        self.assertTrue(endpoint["security"])
        self.assertEqual(endpoint["parameters"][0]["schema"]["format"], "uuid")
