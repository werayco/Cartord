import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from tests import test_transfer_history
import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import IntegrityError

from app.controllers.payment_controller import PaymentProcessorController as Controller
from app.core.utils import get_current_user
from app.db.session import get_db
from app.models import SellerWallet
from app.routers.payment_router import router


def result(wallet):
    value = MagicMock()
    value.scalar_one_or_none.return_value = wallet
    return value


class SellerWalletTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.seller = {"id": uuid4(), "role": "seller"}
        self.db = SimpleNamespace(
            execute=AsyncMock(return_value=result(None)),
            add=MagicMock(), commit=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock(),
        )

    async def request(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.seller
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get("/api/v1/wallets/seller")

    async def test_missing_wallet_returns_valid_zero_balance_response(self):
        async def refresh(wallet):
            wallet.initial_amount = Decimal(SellerWallet.__table__.c.initial_amount.default.arg)
            wallet.current_balance = Decimal(SellerWallet.__table__.c.current_balance.default.arg)
            self.db.execute.return_value = result(wallet)

        self.db.refresh.side_effect = refresh
        response = await self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.json()["initial_amount"]), Decimal("0"))
        self.assertEqual(Decimal(response.json()["current_balance"]), Decimal("0"))
        wallet = self.db.add.call_args.args[0]
        self.assertEqual(wallet.seller_id, self.seller["id"])
        self.db.commit.assert_awaited_once()
        self.db.refresh.assert_awaited_once_with(wallet)
        await self.request()
        await Controller.create_seller_wallet_from_event(
            {"customer_id": self.seller["id"]}, self.db
        )
        self.db.add.assert_called_once()
        self.db.commit.assert_awaited_once()

    async def test_existing_balance_is_preserved_and_lookup_is_owner_scoped(self):
        wallet = SellerWallet(seller_id=self.seller["id"],
                              initial_amount=Decimal("0.00"), current_balance=Decimal("1234.56"))
        self.db.execute.return_value = result(wallet)
        response = await self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_balance"], "1234.56")
        query = self.db.execute.call_args.args[0].compile()
        self.assertIn("seller_wallet.seller_id =", str(query))
        self.assertIn(self.seller["id"], query.params.values())
        self.db.add.assert_not_called()
        self.db.commit.assert_not_awaited()

    async def test_concurrent_creation_returns_winning_wallet_without_resetting_balance(self):
        wallet = SellerWallet(seller_id=self.seller["id"],
                              initial_amount=Decimal("0.00"), current_balance=Decimal("19.25"))
        self.db.execute.side_effect = [result(None), result(wallet)]
        self.db.commit.side_effect = IntegrityError("insert", {}, Exception("duplicate"))
        response = await self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_balance"], "19.25")
        self.db.rollback.assert_awaited_once()
        self.db.refresh.assert_not_awaited()

    async def test_unrelated_integrity_failure_does_not_return_null_or_fake_balance(self):
        self.db.commit.side_effect = IntegrityError("insert", {}, Exception("constraint"))
        response = await self.request()
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Error retrieving seller wallets"})
        self.db.rollback.assert_awaited_once()

    async def test_non_seller_cannot_create_or_read_seller_wallet(self):
        self.seller["role"] = "buyer"
        response = await self.request()
        self.assertEqual(response.status_code, 403)
        self.db.execute.assert_not_awaited()
        self.db.add.assert_not_called()

    async def test_database_failure_is_not_returned_as_wallet(self):
        self.db.execute.side_effect = RuntimeError("unavailable")
        with self.assertRaises(HTTPException) as error:
            await Controller.get_seller_wallet(self.db, self.seller)
        self.assertEqual(error.exception.status_code, 500)
