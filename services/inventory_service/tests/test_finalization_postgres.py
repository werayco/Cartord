import os
import unittest
from uuid import uuid4
from sqlalchemy import select, func, text, event
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

for key, value in {
    "ORDER_DATABASE_URL": "postgresql+asyncpg://postgres@cartord-finalization-test-db/postgres",
    "INVENTORY_DATABASE_URL": "postgresql+asyncpg://postgres@cartord-finalization-test-db/postgres",
    "KAFKA_CLIENT_ID": "test", "KAFKA_BOOTSTRAP_SERVERS": "unused:9092",
    "JWT_PRIVATE_KEY": "test", "SERVICE_SHARED_KEY": "test", "REDIS_HOST": "unused",
}.items():
    os.environ.setdefault(key, value)

from app.db.session import Base
import asyncio
from decimal import Decimal
from app.models import Inventory, OutboxEvent
from app.models.finalization import InventoryFinalization
from app.services.finalization import apply_command

TEST_URL = os.getenv("FINALIZATION_TEST_DATABASE_URL", "")


@unittest.skipUnless(TEST_URL, "Requires disposable PostgreSQL via FINALIZATION_TEST_DATABASE_URL")
class FinalizationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if "@cartord-finalization-test-db/" not in TEST_URL:
            raise RuntimeError("This suite only accepts the isolated test database host")
        self.schema = "finalization_test_" + uuid4().hex
        self.admin = create_async_engine(TEST_URL)
        async with self.admin.begin() as conn:
            await conn.execute(text('CREATE SCHEMA "' + self.schema + '"'))
        self.engine = create_async_engine(TEST_URL, connect_args={"server_settings": {"search_path": self.schema}})
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        await self.seed()

    async def asyncTearDown(self):
        await self.engine.dispose()
        async with self.admin.begin() as conn:
            await conn.execute(text('DROP SCHEMA "' + self.schema + '" CASCADE'))
        await self.admin.dispose()

    async def count(self, model):
        async with self.sessions() as db:
            return (await db.execute(select(func.count()).select_from(model))).scalar_one()

    async def seed(self):
        self.payload = {"version":1,"operation_id":str(uuid4()),"order_id":str(uuid4()),"action":"commit",
                        "items":[{"sku":"A","quantity":2},{"sku":"B","quantity":3}]}
        async with self.sessions() as db, db.begin():
            for sku in ("A","B"):
                db.add(Inventory(sku=sku, name=sku, unit_price=Decimal("10.00"), available_quantity=10,
                                 reserved_quantity=5, images=[]))

    async def apply(self, payload=None):
        async with self.sessions() as db:
            await apply_command(payload or self.payload, db)

    async def balances(self):
        async with self.sessions() as db:
            return [(r.available_quantity,r.reserved_quantity) for r in
                    (await db.execute(select(Inventory).order_by(Inventory.sku))).scalars().all()]

    async def test_concurrent_duplicates_change_stock_once(self):
        await asyncio.gather(*(self.apply() for _ in range(6)))
        self.assertEqual(await self.balances(), [(8,3),(7,2)])
        self.assertEqual(await self.count(InventoryFinalization), 1)
        async with self.sessions() as db:
            kinds = (await db.execute(select(OutboxEvent.event_type))).scalars().all()
        self.assertEqual(kinds.count("inventory.updated"), 2)
        self.assertEqual(kinds.count("inventory.finalization.result"), 6)

    async def test_duplicate_release_does_not_deduct_available_stock(self):
        self.payload["action"]="release"
        await self.apply()
        await self.apply()
        self.assertEqual(await self.balances(), [(10,3),(10,2)])

    async def test_one_invalid_line_changes_nothing_and_reports_review(self):
        self.payload["items"][1]["quantity"]=6
        await self.apply()
        await self.apply()
        self.assertEqual(await self.balances(), [(10,5),(10,5)])
        async with self.sessions() as db:
            receipt = (await db.execute(select(InventoryFinalization))).scalar_one()
            self.assertEqual(receipt.status,"needs_review")
            self.assertEqual(receipt.error,"reservation_insufficient")

    async def test_lost_ack_reemits_saved_result_without_mutations(self):
        await self.apply()
        before = await self.balances()
        await self.apply()
        self.assertEqual(await self.balances(),before)
        async with self.sessions() as db:
            results = (await db.execute(select(OutboxEvent).where(OutboxEvent.event_type=="inventory.finalization.result"))).scalars().all()
            self.assertEqual(results[0].payload, results[1].payload)
            self.assertNotEqual(results[0].id, results[1].id)

    async def test_changed_command_cannot_reuse_order_receipt(self):
        await self.apply()
        self.payload["action"]="release"
        with self.assertRaises(ValueError):
            await self.apply()
        self.assertEqual(await self.balances(),[(8,3),(7,2)])
        self.payload["operation_id"]=str(uuid4())
        with self.assertRaises(ValueError):
            await self.apply()

    async def test_outbox_failure_rolls_back_stock_and_receipt(self):
        def fail(conn,cursor,statement,parameters,context,many):
            if statement.startswith("INSERT INTO inventory_outbox_events"):
                raise RuntimeError("injected outbox failure")
        event.listen(self.engine.sync_engine,"before_cursor_execute",fail)
        try:
            with self.assertRaisesRegex(RuntimeError,"injected"):
                await self.apply()
        finally:
            event.remove(self.engine.sync_engine,"before_cursor_execute",fail)
        self.assertEqual(await self.balances(),[(10,5),(10,5)])
        self.assertEqual(await self.count(InventoryFinalization),0)
        await self.apply()
        self.assertEqual(await self.balances(),[(8,3),(7,2)])

    async def test_additive_migration_creates_expected_table(self):
        import importlib.util
        from pathlib import Path
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        from sqlalchemy import inspect
        path = Path(__file__).parents[1]/"alembic/versions/20261231_stock_finalization.py"
        spec = importlib.util.spec_from_file_location("test_finalization_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        def check(connection):
            InventoryFinalization.__table__.drop(connection)
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.upgrade()  # Compatible with a local create_all-created table.
            inspector = inspect(connection)
            self.assertEqual({col["name"] for col in inspector.get_columns(InventoryFinalization.__tablename__)},
                             set(InventoryFinalization.__table__.columns.keys()))
            self.assertTrue(inspector.get_unique_constraints(InventoryFinalization.__tablename__))
        async with self.engine.begin() as connection:
            await connection.run_sync(check)
