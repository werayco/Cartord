"""Run with TRANSFER_DB_TESTS=1 and a disposable PAYMENT_DATABASE_URL."""
import asyncio
import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch, AsyncMock, MagicMock

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.db.session import Base
from app.models import Transfer, UserWallet, OutboxEvent, Payment
from app.core.schemas import StartTransfer, VerifyOTP
from app.routers.transfers import start, verify
from app.controllers.payment_controller import PaymentProcessorController as Processor


class ValidationTests(unittest.TestCase):
    def test_amount_and_identity_validation(self):
        for amount in ("0", "-1", "1.001", "NaN", "Infinity", "1000001"):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                StartTransfer(recipient_id=uuid4(), idempotency_key=uuid4(), amount=amount)
        with self.assertRaises(ValidationError):
            StartTransfer(recipient_id=uuid4(), idempotency_key=uuid4(), amount="1", sender_id=uuid4())
        with self.assertRaises(ValidationError):
            VerifyOTP(otp="12345")


class ConsumerRetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_message_is_retried_before_offset_commit(self):
        with patch("confluent_kafka.Consumer"), patch("confluent_kafka.Producer"), patch(
            "opentelemetry.instrumentation.confluent_kafka.ConfluentKafkaInstrumentor"
        ):
            from app.kafka import consumer as module
            worker = module.KafkaConsumer()
        message = MagicMock()
        message.error.return_value = None
        message.topic.return_value = "payment"
        message.partition.return_value = 0
        message.offset.return_value = 7
        message.headers.return_value = [("eventType", b"transfer.execute.requested")]
        message.value.return_value = b'{"transfer_id":"test","sender_id":"test"}'
        calls = 0
        def poll(timeout):
            nonlocal calls
            calls += 1
            if calls <= 2:
                return message
            worker.stop()
            return None
        worker.consumer = MagicMock()
        worker.consumer.poll.side_effect = poll
        with patch.object(module, "AsyncSessionLocal") as sessions, patch.object(
            Processor, "process_authorized_transfer", new=AsyncMock(side_effect=[RuntimeError("database unavailable"), None])
        ) as process, patch.object(module.asyncio, "sleep", new=AsyncMock()), self.assertLogs(module.logger, level="ERROR"):
            sessions.return_value.__aenter__ = AsyncMock()
            sessions.return_value.__aexit__ = AsyncMock(return_value=False)
            await worker.consume()
        self.assertEqual(process.await_count, 2)
        worker.consumer.seek.assert_called_once()
        self.assertEqual(worker.consumer.seek.call_args.args[0].offset, 7)
        worker.consumer.commit.assert_called_once_with(message)
        worker.consumer.close.assert_called_once()


@unittest.skipUnless(os.environ.get("TRANSFER_DB_TESTS"), "Enable disposable PostgreSQL tests explicitly")
class TransferTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)
        self.schema = "transfer_test_" + uuid4().hex
        self.engine = create_async_engine(settings.PAYMENT_DATABASE_URL)
        scoped = self.engine.execution_options(schema_translate_map={None: self.schema})
        async with scoped.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA "{self.schema}"'))
            await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=[
                Transfer.__table__, UserWallet.__table__, OutboxEvent.__table__]))
        self.sessions = async_sessionmaker(scoped, expire_on_commit=False)
        self.sender, self.recipient = uuid4(), uuid4()
        self.user = {"id": str(self.sender), "email": "sender@example.com", "role": "buyer"}
        self.body = StartTransfer(recipient_id=self.recipient, recipient_name="Ada Example", amount="12.34", idempotency_key=uuid4())
        async with self.sessions() as db:
            db.add_all([UserWallet(customer_id=self.sender, current_balance=100),
                        UserWallet(customer_id=self.recipient, current_balance=0)])
            await db.commit()

    async def asyncTearDown(self):
        async with self.engine.begin() as conn:
            await conn.execute(text(f'DROP SCHEMA "{self.schema}" CASCADE'))
        await self.engine.dispose()

    async def initiate(self, body=None):
        async with self.sessions() as db:
            return await start(body or self.body, self.user, db)

    async def test_new_transfer_stores_recipient_name_and_returns_creation_time(self):
        with patch("aiohttp.ClientSession") as client:
            result = await self.initiate()
            client.assert_not_called()
        async with self.sessions() as db:
            row = (await db.execute(select(Transfer))).scalar_one()
            self.assertEqual(row.recipient_name, "Ada Example")
            details = await Processor.get_transfer_status(row.id, db, self.user)
            self.assertEqual(details["id"], result["id"])
            self.assertEqual(details["amount"], "12.34")
            self.assertEqual(details["recipient_name"], "Ada Example")
            self.assertEqual(details["created_at"], row.created_at.isoformat())
            self.assertNotIn("recipient_id", details)

    def ai_event(self):
        return {"transfer_id": str(uuid4()), "idempotency_key": str(uuid4()),
                "sender_id": str(self.sender), "recipient_id": str(self.recipient), "recipient_name": "Ada Example",
                "amount": "12.34", "otp": "012345"}

    async def initiate_ai(self, event):
        async with self.sessions() as db:
            await Processor.process_transfer_request(event, db)

    async def test_ai_creation_retries_preserve_otp_and_do_not_send_another_email(self):
        import hashlib
        event = self.ai_event()
        await asyncio.gather(self.initiate_ai(event), self.initiate_ai(event))
        async with self.sessions() as db:
            rows = (await db.execute(select(Transfer))).scalars().all()
            self.assertEqual(len(rows), 1)
            transfer = rows[0]
            self.assertEqual(transfer.status, "awaiting_otp")
            self.assertEqual(transfer.recipient_name, "Ada Example")
            self.assertEqual(str(transfer.id), event["transfer_id"])
            self.assertEqual(transfer.otp_hash, hashlib.sha256(event["otp"].encode()).hexdigest())
            expiry = transfer.otp_expires_at
        await self.initiate_ai(dict(event, otp="654321"))
        async with self.sessions() as db:
            transfer = await db.get(Transfer, event["transfer_id"])
            self.assertEqual(transfer.otp_expires_at, expiry)
            self.assertEqual(transfer.otp_hash, hashlib.sha256(event["otp"].encode()).hexdigest())
        self.assertEqual(await self.events("transfer.otp.requested"), [])
        for _ in range(2):
            async with self.sessions() as db:
                await Processor.process_transfer_confirmation(event, db)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("87.66"))
        self.assertEqual(len(await self.events("transfer.completed")), 1)

    async def test_ai_duplicate_key_rejects_changed_transfer_details(self):
        event = self.ai_event()
        await self.initiate_ai(event)
        for changes in ({"amount": "20"}, {"transfer_id": str(uuid4())},
                        {"sender_id": str(self.recipient), "recipient_id": str(self.sender)}):
            with self.subTest(changes=changes), self.assertRaises(HTTPException) as error:
                await self.initiate_ai(dict(event, **changes))
            self.assertEqual(error.exception.status_code, 409)

    async def test_ai_uses_shared_amount_and_wallet_validation(self):
        event = self.ai_event()
        for changes in ({"amount": "0"}, {"amount": "1.001"}, {"amount": "NaN"},
                        {"recipient_id": str(self.sender)}, {"recipient_id": str(uuid4())}):
            with self.subTest(changes=changes), self.assertRaises(HTTPException):
                await self.initiate_ai(dict(event, **changes))
        async with self.sessions() as db:
            self.assertEqual((await db.execute(select(Transfer))).scalars().all(), [])

    async def test_legacy_pending_ai_transfer_can_still_be_confirmed(self):
        event = self.ai_event()
        await self.initiate_ai(event)
        async with self.sessions() as db:
            transfer = await db.get(Transfer, event["transfer_id"])
            transfer.status = "pending"
            await db.commit()
        async with self.sessions() as db:
            await Processor.process_transfer_confirmation(event, db)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("87.66"))

    async def events(self, kind):
        async with self.sessions() as db:
            return (await db.execute(select(OutboxEvent).where(OutboxEvent.event_type == kind))).scalars().all()

    async def authorize(self, transfer_id, otp=None, user=None):
        if otp is None:
            otp = (await self.events("transfer.otp.requested"))[0].payload["otp"]
        async with self.sessions() as db:
            return await verify(transfer_id, VerifyOTP(otp=otp), user or self.user, db)

    async def execute(self, event):
        async with self.sessions() as db:
            await Processor.process_authorized_transfer(event, db)

    async def balances(self):
        async with self.sessions() as db:
            return {str(w.customer_id): w.current_balance for w in (await db.execute(select(UserWallet))).scalars()}

    async def test_concurrent_retries_and_exactly_once_debit(self):
        first, retry = await asyncio.gather(self.initiate(), self.initiate())
        self.assertEqual(first, retry)
        self.assertEqual(first["status"], "awaiting_otp")
        self.assertEqual(len(await self.events("transfer.otp.requested")), 1)
        self.assertEqual(await self.events("transfer.execute.requested"), [])
        await asyncio.gather(self.authorize(first["id"]), self.authorize(first["id"]))
        events = await self.events("transfer.execute.requested")
        self.assertEqual(len(events), 1)
        self.assertNotIn("otp", events[0].payload)
        await asyncio.gather(self.execute(events[0].payload), self.execute(events[0].payload))
        balance = await self.balances()
        self.assertEqual(balance[str(self.sender)], Decimal("87.66"))
        self.assertEqual(balance[str(self.recipient)], Decimal("12.34"))
        self.assertEqual(len(await self.events("transfer.completed")), 1)
        self.assertEqual((await self.authorize(first["id"]))["status"], "completed")

    async def test_idempotency_conflict_and_rate_limit(self):
        await self.initiate()
        for body, code in ((self.body.model_copy(update={"amount": Decimal("20")}), 409),
                           (self.body.model_copy(update={"idempotency_key": uuid4()}), 429)):
            with self.assertRaises(HTTPException) as error:
                await self.initiate(body)
            self.assertEqual(error.exception.status_code, code)

    async def test_wrong_owner_and_role(self):
        transfer = await self.initiate()
        for user, code in ((dict(self.user, id=str(self.recipient)), 404),
                           (dict(self.user, role="seller"), 403)):
            with self.assertRaises(HTTPException) as error:
                await self.authorize(transfer["id"], user=user)
            self.assertEqual(error.exception.status_code, code)
        self.assertEqual(await self.events("transfer.execute.requested"), [])

    async def test_attempt_limit_persists_and_correct_code_cannot_unlock(self):
        transfer = await self.initiate()
        actual = (await self.events("transfer.otp.requested"))[0].payload["otp"]
        wrong = "000000" if actual != "000000" else "111111"
        for attempt in range(5):
            with self.assertRaises(HTTPException) as error:
                await self.authorize(transfer["id"], wrong)
            self.assertEqual(error.exception.status_code, 429 if attempt == 4 else 400)
        with self.assertRaises(HTTPException):
            await self.authorize(transfer["id"], actual)
        self.assertEqual(await self.events("transfer.execute.requested"), [])

    async def test_expired_otp(self):
        transfer = await self.initiate()
        async with self.sessions() as db:
            row = await db.get(Transfer, transfer["id"])
            row.otp_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.commit()
        with self.assertRaises(HTTPException):
            await self.authorize(transfer["id"])
        self.assertEqual(await self.events("transfer.execute.requested"), [])

    async def test_insufficient_funds_does_not_move_money(self):
        transfer = await self.initiate(self.body.model_copy(update={"amount": Decimal("101")}))
        await self.authorize(transfer["id"])
        event = (await self.events("transfer.execute.requested"))[0].payload
        await self.execute(event)
        await self.execute(event)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("100"))
        self.assertEqual(len(await self.events("transfer.failed")), 1)

    async def test_failed_commit_rolls_back_transfer_and_outbox(self):
        async with self.sessions() as db:
            with patch.object(db, "commit", new=AsyncMock(side_effect=RuntimeError("database unavailable"))):
                with self.assertRaises(RuntimeError):
                    await start(self.body, self.user, db)
        self.assertEqual(await self.events("transfer.otp.requested"), [])
        async with self.sessions() as db:
            self.assertEqual((await db.execute(select(Transfer))).scalars().all(), [])

    async def test_failed_settlement_commit_can_be_retried(self):
        transfer = await self.initiate()
        await self.authorize(transfer["id"])
        event = (await self.events("transfer.execute.requested"))[0].payload
        async with self.sessions() as db:
            with patch.object(db, "commit", new=AsyncMock(side_effect=RuntimeError("database unavailable"))):
                with self.assertRaises(RuntimeError):
                    await Processor.process_authorized_transfer(event, db)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("100"))
        self.assertEqual(await self.events("transfer.completed"), [])
        await self.execute(event)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("87.66"))

    async def test_unverified_transfer_cannot_execute(self):
        transfer = await self.initiate()
        await self.execute({"transfer_id": transfer["id"], "sender_id": str(self.sender)})
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("100"))
        self.assertEqual(await self.events("transfer.completed"), [])

    async def test_self_transfer_and_missing_wallet(self):
        for recipient, code in ((self.sender, 400), (uuid4(), 404)):
            with self.assertRaises(HTTPException) as error:
                await self.initiate(self.body.model_copy(update={"recipient_id": recipient}))
            self.assertEqual(error.exception.status_code, code)
        self.assertEqual(await self.events("transfer.otp.requested"), [])

    async def test_migration_preserves_existing_balances(self):
        import importlib.util
        from pathlib import Path
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        path = Path(__file__).parents[1] / "alembic/versions/20261222_payment_owned_transfers.py"
        spec = importlib.util.spec_from_file_location("transfer_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        async with self.engine.begin() as conn:
            await conn.execute(text(f'SET LOCAL search_path TO "{self.schema}"'))
            await conn.execute(text("ALTER TABLE wallet_transfers DROP COLUMN otp_attempts"))
            await conn.execute(text("ALTER TABLE user_wallet ALTER COLUMN current_balance TYPE integer"))
            def upgrade(connection):
                with patch.object(migration, "op", Operations(MigrationContext.configure(connection))):
                    migration.upgrade()
                    migration.upgrade()  # Tolerates tables/columns already created on startup.
            await conn.run_sync(upgrade)
        transfer = await self.initiate()
        await self.authorize(transfer["id"])
        await self.execute((await self.events("transfer.execute.requested"))[0].payload)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("87.66"))

    async def test_checkout_accepts_decimal_wallet_balance(self):
        async with self.engine.begin() as conn:
            await conn.execute(text(f'SET LOCAL search_path TO "{self.schema}"'))
            await conn.run_sync(lambda c: Payment.__table__.create(c, checkfirst=True))
        async with self.sessions() as db:
            await Processor.process_payment({
                "order_id": str(uuid4()), "customer_id": str(self.sender),
                "sku": "test", "quantity": 1, "unit_price": 12.34,
                "email": self.user["email"],
            }, db)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("87.66"))

    async def test_cancelled_transfer_cannot_authorize(self):
        transfer = await self.initiate()
        async with self.sessions() as db:
            result = await Processor.cancel_transfer(transfer["id"], self.user, db)
            self.assertEqual(result["status"], "cancelled")
        with self.assertRaises(HTTPException):
            await self.authorize(transfer["id"])
        self.assertEqual(await self.events("transfer.execute.requested"), [])

    async def test_resend_is_rate_limited_and_preserves_attempt_count(self):
        transfer = await self.initiate()
        async with self.sessions() as db:
            with self.assertRaises(HTTPException) as error:
                await Processor.resend_transfer_otp(transfer["id"], self.user, db)
            self.assertEqual(error.exception.status_code, 429)
        async with self.sessions() as db:
            row = await db.get(Transfer, transfer["id"])
            row.otp_attempts = 2
            row.otp_expires_at = datetime.now(timezone.utc) + timedelta(minutes=8)
            await db.commit()
        async with self.sessions() as db:
            await Processor.resend_transfer_otp(transfer["id"], self.user, db)
        events = await self.events("transfer.otp.requested")
        self.assertEqual(len(events), 2)
        async with self.sessions() as db:
            row = await db.get(Transfer, transfer["id"])
            self.assertEqual(row.otp_attempts, 2)
            import hashlib
            self.assertIn(row.otp_hash, [hashlib.sha256(e.payload["otp"].encode()).hexdigest() for e in events])

    async def test_existing_registration_preserves_wallet_balance(self):
        async with self.sessions() as db:
            await Processor.create_buyer_wallet_from_event({"customer_id": str(self.recipient),
                "name": "Test Recipient", "username": "recipient", "email": "recipient@example.com"}, db)
        self.assertEqual((await self.balances())[str(self.recipient)], Decimal("0"))

    async def test_delegated_read_token_cannot_transfer(self):
        async with self.sessions() as db:
            with self.assertRaises(HTTPException) as error:
                await start(self.body, dict(self.user, act={"sub": "ai"}, scope="wallet:read"), db)
            self.assertEqual(error.exception.status_code, 403)

    async def test_transfer_context_migration_is_repeatable_and_preserves_balances(self):
        import importlib.util
        from pathlib import Path
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        path = Path(__file__).parents[1] / "alembic/versions/20261227_transfer_directory.py"
        spec = importlib.util.spec_from_file_location("directory_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        async with self.engine.begin() as conn:
            await conn.execute(text(f'SET LOCAL search_path TO "{self.schema}"'))
            await conn.execute(text("ALTER TABLE wallet_transfers DROP COLUMN conversation_id"))
            def upgrade(connection):
                with patch.object(migration, "op", Operations(MigrationContext.configure(connection))):
                    migration.upgrade()
                    migration.upgrade()
            await conn.run_sync(upgrade)
        self.assertEqual((await self.balances())[str(self.sender)], Decimal("100"))


if __name__ == "__main__":
    unittest.main()
