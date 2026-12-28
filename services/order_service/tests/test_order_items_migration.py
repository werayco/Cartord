"""Run only against a disposable database via ORDER_MIGRATION_TEST_URL."""
import os
import runpy
import unittest
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@unittest.skipUnless(os.getenv("ORDER_MIGRATION_TEST_URL"), "Requires a disposable database")
class MigrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_backfill_preserves_order_ids_and_outbox(self):
        engine = create_async_engine(os.environ["ORDER_MIGRATION_TEST_URL"])
        root = Path(__file__).resolve().parents[1] / "alembic" / "versions"
        seller = runpy.run_path(str(root / "7c4d29d1afe8_added_seller_id_to_order_table.py"))
        items = runpy.run_path(str(root / "20261227_order_items.py"))
        async with engine.begin() as conn:
            await conn.execute(text('CREATE TABLE "order" (id integer PRIMARY KEY, sku text NOT NULL, quantity integer NOT NULL, unit_price numeric(10,2) NOT NULL)'))
            await conn.execute(text("CREATE TABLE outbox_events (id integer PRIMARY KEY, payload text)"))
            await conn.execute(text("INSERT INTO outbox_events VALUES (1, 'keep-me')"))
            await conn.execute(text("INSERT INTO \"order\" VALUES (1, 'SKU-A', 3, 12.35)"))
            def upgrade(connection):
                with Operations.context(MigrationContext.configure(connection)):
                    seller["upgrade"]()
                    seller["upgrade"]()  # Safe for databases created by application startup.
                    items["upgrade"]()
            await conn.run_sync(upgrade)
            row = (await conn.execute(text('SELECT id, order_items FROM "order"'))).one()
            self.assertEqual(row.id, 1)
            self.assertEqual(row.order_items[0]["item_amount"], 37.05)
            self.assertEqual(row.order_items[0]["item_name"], "SKU-A")
            self.assertEqual((await conn.execute(text('SELECT payload FROM outbox_events'))).scalar_one(), "keep-me")
            await conn.execute(text("INSERT INTO \"order\" (id, sku, quantity, unit_price, order_items) VALUES (2, NULL, 2, NULL, '[]'::jsonb)"))
            def downgrade(connection):
                with Operations.context(MigrationContext.configure(connection)):
                    items["downgrade"]()
            with self.assertRaisesRegex(RuntimeError, "multi-item orders"):
                await conn.run_sync(downgrade)
        await engine.dispose()
