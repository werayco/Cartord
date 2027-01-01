import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.models.wishlist import Wishlist
from app.controllers.wishlist_controller import list_wishlist, owner, remove_wishlist, save_wishlist


class WishlistTests(unittest.IsolatedAsyncioTestCase):
    def session(self):
        db = MagicMock()
        db.begin.return_value.__aenter__ = AsyncMock()
        db.begin.return_value.__aexit__ = AsyncMock(return_value=False)
        db.execute = AsyncMock(return_value=MagicMock())
        return db

    def test_identity_comes_from_authenticated_buyer(self):
        user_id = uuid4()
        self.assertEqual(owner({"id": str(user_id), "role": "buyer"}), user_id)
        for user in [{"id": str(user_id), "role": "seller"}, {"id": "invalid", "role": "buyer"}]:
            with self.assertRaises(HTTPException):
                owner(user)

    def test_schema_prevents_duplicates_and_cascades_product_deletion(self):
        table = Wishlist.__table__
        unique = next(c for c in table.constraints if c.name == "uq_wishlist_user_sku")
        self.assertEqual(list(unique.columns.keys()), ["user_id", "sku"])
        foreign_key = next(iter(table.c.sku.foreign_keys))
        self.assertEqual(foreign_key.target_fullname, "inventory.sku")
        self.assertEqual(foreign_key.ondelete, "CASCADE")

    async def test_missing_product_does_not_save(self):
        db = self.session()
        db.execute.return_value.scalar_one_or_none.return_value = None
        with self.assertRaises(HTTPException) as error:
            await save_wishlist("missing", db, {"id": str(uuid4()), "role": "buyer"})
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.execute.await_count, 1)

    async def test_save_is_idempotent_and_scoped(self):
        db = self.session()
        user_id = uuid4()
        await save_wishlist("CTD-0001", db, {"id": str(user_id), "role": "buyer"})
        statement = db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
        self.assertIn("ON CONFLICT ON CONSTRAINT uq_wishlist_user_sku DO NOTHING", str(statement))
        self.assertEqual(statement.params["user_id"], user_id)


    async def test_delete_cannot_remove_another_buyers_item(self):
        db = self.session()
        user_id = uuid4()
        await remove_wishlist("CTD-0001", db, {"id": str(user_id), "role": "buyer"})
        statement = db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
        self.assertEqual(statement.params["user_id_1"], user_id)
        self.assertEqual(statement.params["sku_1"], "CTD-0001")

    async def test_list_returns_live_price_and_free_stock(self):
        db = self.session()
        user_id = uuid4()
        entry = SimpleNamespace(id=uuid4(), sku="CTD-0001", created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc))
        product = SimpleNamespace(sku=entry.sku, name="Chair", description="Wood", unit_price=Decimal("99.50"), available_quantity=5, reserved_quantity=2, is_active=True, images=[])
        db.execute.return_value.all.return_value = [(entry, product)]
        result = await list_wishlist(db, {"id": str(user_id), "role": "buyer"})
        self.assertEqual(result[0]["product"]["unit_price"], "99.50")
        self.assertEqual(result[0]["product"]["available_quantity"], 3)
        statement = db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
        self.assertEqual(statement.params["user_id_1"], user_id)
        product.is_active = False
        self.assertEqual((await list_wishlist(db, {"id": str(user_id), "role": "buyer"}))[0]["product"]["available_quantity"], 0)
