import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from tests import test_transfer_history
from app.controllers.payment_controller import PaymentProcessorController as Controller
from app.models import SellerWallet, UserWallet


class WalletRegistrationTests(unittest.IsolatedAsyncioTestCase):
    def database(self, existing=None):
        result = MagicMock()
        result.scalar_one_or_none.return_value = existing
        return SimpleNamespace(execute=AsyncMock(return_value=result), add=MagicMock(),
                               commit=AsyncMock(), rollback=AsyncMock())

    def cases(self):
        return [(Controller.create_buyer_wallet_from_event, UserWallet, "customer_id"),
                (Controller.create_seller_wallet_from_event, SellerWallet, "seller_id")]

    async def test_standard_and_legacy_google_events_create_the_correct_wallet(self):
        owner = uuid4()
        for method, model, owner_field in self.cases():
            for event in ({"customer_id": str(owner)}, {"user_id": str(owner)},
                          {"customer_id": str(owner), "user_id": str(owner)}):
                with self.subTest(model=model.__name__, keys=list(event)):
                    db = self.database()
                    await method(event, db)
                    wallet = db.add.call_args.args[0]
                    self.assertIsInstance(wallet, model)
                    self.assertEqual(getattr(wallet, owner_field), owner)
                    db.commit.assert_awaited_once()

    async def test_replayed_registration_preserves_existing_wallet(self):
        for method, _, _ in self.cases():
            db = self.database(existing=object())
            await method({"user_id": str(uuid4())}, db)
            db.add.assert_not_called()
            db.commit.assert_not_awaited()

    async def test_invalid_events_raise_for_dead_letter_handling(self):
        events = [{}, {"user_id": "not-a-uuid"}, {"customer_id": []}, [],
                  {"customer_id": str(uuid4()), "user_id": str(uuid4())}]
        for method, _, _ in self.cases():
            for event in events:
                with self.subTest(method=method.__name__, event=event):
                    db = self.database()
                    with self.assertRaises(ValueError):
                        await method(event, db)
                    db.execute.assert_not_awaited()
                    db.add.assert_not_called()

    async def test_database_failure_rolls_back_and_remains_retryable(self):
        for method, _, _ in self.cases():
            db = self.database()
            db.commit.side_effect = RuntimeError("database unavailable")
            with self.assertRaises(RuntimeError):
                await method({"customer_id": str(uuid4())}, db)
            db.rollback.assert_awaited_once()
