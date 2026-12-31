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
from datetime import datetime, timedelta, timezone
import asyncio
from unittest.mock import patch
from app.core.schemas import OrderStatus
from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.models.inventory_operation import InventoryOperation
from app.services.inventory_finalization import initialize, acknowledge, retry_due
from app.jobs.reconcile_inventory import report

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
        self.order_id = uuid4()
        async with self.sessions() as db, db.begin():
            db.add(Order(id=self.order_id, customer_id=uuid4(), quantity=3, status=OrderStatus.PENDING,
                order_items=[{"sku":"A", "item_quantity":1,"item_amount":"10.00"},
                             {"sku":"B", "item_quantity":2,"item_amount":"20.00"}]))

    async def initialize(self, action="commit"):
        async with self.sessions() as db:
            await initialize({"order_id": str(self.order_id)}, db, action)

    async def operation(self):
        async with self.sessions() as db:
            return (await db.execute(select(InventoryOperation))).scalar_one()

    async def test_concurrent_duplicate_payment_events_create_one_command(self):
        await asyncio.gather(*(self.initialize() for _ in range(6)))
        self.assertEqual(await self.count(InventoryOperation), 1)
        self.assertEqual(await self.count(OutboxEvent), 1)
        async with self.sessions() as db:
            self.assertEqual((await db.get(Order, self.order_id)).status, OrderStatus.CONFIRMED)
        self.assertEqual((await self.operation()).status, "pending")

    async def test_release_command_and_opposite_replay(self):
        await self.initialize("release")
        await self.initialize("commit")
        self.assertEqual((await self.operation()).action, "release")
        self.assertEqual(await self.count(OutboxEvent), 1)

    async def test_outbox_failure_rolls_back_status_and_operation(self):
        def fail(conn, cursor, statement, parameters, context, many):
            if statement.startswith("INSERT INTO outbox_events"):
                raise RuntimeError("injected outbox failure")
        event.listen(self.engine.sync_engine, "before_cursor_execute", fail)
        try:
            with self.assertRaisesRegex(RuntimeError, "injected"):
                await self.initialize()
        finally:
            event.remove(self.engine.sync_engine, "before_cursor_execute", fail)
        self.assertEqual(await self.count(InventoryOperation), 0)
        async with self.sessions() as db:
            self.assertEqual((await db.get(Order, self.order_id)).status, OrderStatus.PENDING)

    async def test_reconciliation_republishes_same_operation_once_concurrently(self):
        await self.initialize()
        first = await self.operation()
        now = first.next_attempt_at + timedelta(seconds=1)
        async def retry():
            async with self.sessions() as db:
                return await retry_due(db, now)
        self.assertEqual(sum(await asyncio.gather(retry(), retry())), 1)
        current = await self.operation()
        self.assertEqual(current.id, first.id)
        self.assertEqual(current.attempts, 2)
        self.assertGreater(current.next_attempt_at, now)
        async with self.sessions() as db:
            rows = (await db.execute(select(OutboxEvent))).scalars().all()
            self.assertEqual(rows[0].payload, rows[1].payload)
            self.assertNotEqual(rows[0].id, rows[1].id)

    async def test_ack_stops_retries_and_replays_are_harmless(self):
        await self.initialize()
        operation = await self.operation()
        payload = {"operation_id":str(operation.id),"order_id":str(self.order_id),"action":"commit","status":"completed"}
        for _ in range(2):
            async with self.sessions() as db:
                await acknowledge(payload, db)
        async with self.sessions() as db:
            self.assertEqual(await retry_due(db, datetime.now(timezone.utc)+timedelta(days=1)), 0)
        self.assertEqual((await self.operation()).status, "completed")

    async def test_mismatched_ack_does_not_complete_operation(self):
        await self.initialize()
        operation = await self.operation()
        async with self.sessions() as db:
            with self.assertRaises(ValueError):
                await acknowledge({"operation_id":str(operation.id),"order_id":str(uuid4()),"action":"commit","status":"completed"}, db)
        self.assertEqual((await self.operation()).status, "pending")

    async def test_rejected_and_legacy_operations_reported_without_replay(self):
        await self.initialize()
        operation = await self.operation()
        legacy = uuid4()
        async with self.sessions() as db:
            await acknowledge({"operation_id":str(operation.id),"order_id":str(self.order_id),"action":"commit","status":"needs_review","error":"reservation_insufficient"}, db)
        async with self.sessions() as db, db.begin():
            db.add(Order(id=legacy, customer_id=uuid4(), quantity=1, status=OrderStatus.CONFIRMED, order_items=[]))
        async with self.sessions() as db:
            result = await report(db)
        self.assertEqual(result["counts"], {"needs_review":1})
        self.assertEqual(result["legacy_order_ids_sample"], [str(legacy)])
        async with self.sessions() as db:
            self.assertEqual(await retry_due(db,datetime.now(timezone.utc)+timedelta(days=1)),0)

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
            InventoryOperation.__table__.drop(connection)
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.upgrade()  # Compatible with a local create_all-created table.
            inspector = inspect(connection)
            self.assertEqual({col["name"] for col in inspector.get_columns(InventoryOperation.__tablename__)},
                             set(InventoryOperation.__table__.columns.keys()))
            self.assertTrue(inspector.get_unique_constraints(InventoryOperation.__tablename__))
        async with self.engine.begin() as connection:
            await connection.run_sync(check)
