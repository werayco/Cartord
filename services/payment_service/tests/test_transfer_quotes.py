import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4
from unittest.mock import AsyncMock, MagicMock, patch
from tests.test_exchange_rates import NOW
from fastapi import HTTPException
from pydantic import ValidationError
from app.services.transfer_quotes import QuoteRequest, quote_amount, create_transfer_with_quote, confirm_transfer
from app.controllers.transfer_controller import TransferController


class QuoteMathTests(unittest.TestCase):
    def test_usd_multiplies_rate_and_rounds_ngn(self):
        info = {"available": True, "rate": "1393.18580000", "expires_at": (NOW + timedelta(hours=1)).isoformat()}
        rate, amount, expiry = quote_amount(Decimal("10.00"), "USD", info, NOW)
        self.assertEqual(amount, Decimal("13931.86"))
        self.assertEqual(rate, Decimal("1393.18580000"))
        self.assertEqual(expiry, NOW + timedelta(minutes=5))

    def test_rate_expiry_caps_quote(self):
        expiry = NOW + timedelta(seconds=20)
        self.assertEqual(quote_amount(Decimal("1"), "USD", {"available": True, "rate": "1500", "expires_at": expiry.isoformat()}, NOW)[2], expiry)

    def test_ngn_needs_no_rate(self):
        self.assertEqual(quote_amount(Decimal("100.01"), "NGN", {}, NOW)[1], Decimal("100.01"))

    def test_unavailable_rate_and_ngn_limits_rejected(self):
        with self.assertRaises(HTTPException):
            quote_amount(Decimal("10"), "USD", {"available": False}, NOW)
        for value in ["0.001", "1000000.01"]:
            with self.assertRaises(HTTPException):
                quote_amount(Decimal(value), "NGN", {}, NOW)

    def test_invalid_input_and_client_ngn_override_rejected(self):
        for extra in [{"amount": "NaN"}, {"amount": "-1"}, {"amount": "1.001"}, {"currency": "EUR"}, {"amount_ngn": "1"}]:
            with self.assertRaises(ValidationError):
                QuoteRequest(**{"recipient_id": uuid4(), "idempotency_key": uuid4(), "amount": "10", **extra})


class QuoteFlowTests(unittest.IsolatedAsyncioTestCase):
    def database(self, values):
        db = MagicMock()
        context = MagicMock()
        context.__aenter__ = AsyncMock()
        context.__aexit__ = AsyncMock(return_value=False)
        db.begin.return_value = context
        results = []
        for value in values:
            result = MagicMock()
            result.scalar_one_or_none.return_value = value
            result.first.return_value = value
            results.append(result)
        db.execute = AsyncMock(side_effect=results)
        db.get = AsyncMock()
        db.flush = AsyncMock()
        db.commit = AsyncMock()
        return db, context

    def fixture(self):
        sender, recipient = uuid4(), uuid4()
        body = QuoteRequest(recipient_id=recipient, amount="10.00", currency="NGN", idempotency_key=uuid4())
        user = {"id": str(sender), "role": "buyer", "email": "test@example.com"}
        return body, user

    async def test_creation_adds_both_records_in_one_transaction_without_otp(self):
        body, user = self.fixture()
        db, transaction = self.database([SimpleNamespace(), None, SimpleNamespace()])
        result = await create_transfer_with_quote(body, user, db)
        self.assertEqual(result["status"], "awaiting_confirmation")
        self.assertEqual(result["amount_ngn"], "10.00")
        records = [call.args[0] for call in db.add.call_args_list]
        self.assertEqual([row.__tablename__ for row in records], ["wallet_transfers", "transfer_quotes"])
        self.assertEqual(records[1].transfer_id, records[0].id)
        self.assertIsNone(records[0].otp_hash)
        db.begin.assert_called_once()
        db.flush.assert_awaited_once()
        transaction.__aexit__.assert_awaited_once_with(None, None, None)
        db.commit.assert_not_awaited()  # Only the transaction context commits.

    async def test_insert_failure_exits_transaction_with_error(self):
        body, user = self.fixture()
        db, transaction = self.database([SimpleNamespace(), None, SimpleNamespace()])
        db.flush.side_effect = RuntimeError("simulated database failure")
        with self.assertRaises(RuntimeError):
            await create_transfer_with_quote(body, user, db)
        self.assertIs(transaction.__aexit__.call_args.args[0], RuntimeError)
        db.commit.assert_not_awaited()

    async def test_stale_rate_adds_neither_record(self):
        body, user = self.fixture()
        body.currency = "USD"
        db, transaction = self.database([SimpleNamespace(), None, SimpleNamespace()])
        db.get.return_value = None
        with self.assertRaises(HTTPException):
            await create_transfer_with_quote(body, user, db)
        db.add.assert_not_called()

    async def test_creation_retry_reuses_both_records_and_original_rate(self):
        body, user = self.fixture()
        transfer = SimpleNamespace(id=uuid4(), sender_id=UUID(user["id"]), recipient_id=body.recipient_id,
                                   status="awaiting_confirmation", conversation_id=None)
        quote = SimpleNamespace(id=uuid4(), input_amount=body.amount, input_currency="NGN",
            amount_ngn=Decimal("10.00"), rate=Decimal("1"), expires_at=datetime.now(timezone.utc))
        db, _ = self.database([SimpleNamespace(), transfer, quote])
        result = await create_transfer_with_quote(body, user, db)
        self.assertEqual(result["id"], str(transfer.id))
        db.add.assert_not_called()
        db.get.assert_not_awaited()

    async def test_reused_idempotency_key_with_changed_amount_is_rejected(self):
        body, user = self.fixture()
        transfer = SimpleNamespace(id=uuid4(), sender_id=UUID(user["id"]), recipient_id=body.recipient_id, conversation_id=None)
        quote = SimpleNamespace(input_amount=Decimal("12"), input_currency="NGN")
        db, _ = self.database([SimpleNamespace(), transfer, quote])
        with self.assertRaises(HTTPException) as error:
            await create_transfer_with_quote(body, user, db)
        self.assertEqual(error.exception.status_code, 409)
        db.add.assert_not_called()

    async def test_confirmation_updates_existing_transfer_and_emits_only_otp(self):
        body, user = self.fixture()
        transfer = SimpleNamespace(id=uuid4(), sender_id=UUID(user["id"]), recipient_id=body.recipient_id,
            status="awaiting_confirmation", amount=Decimal("10"), conversation_id=None)
        quote = SimpleNamespace(sender_id=transfer.sender_id, recipient_id=transfer.recipient_id,
            amount_ngn=transfer.amount, expires_at=datetime.now(timezone.utc)+timedelta(minutes=5))
        db, transaction = self.database([transfer, quote, SimpleNamespace(), None])
        result = await confirm_transfer(transfer.id, user, db)
        self.assertEqual(result["id"], str(transfer.id))
        self.assertEqual(result["status"], "awaiting_otp")
        self.assertEqual(transfer.otp_expires_at, quote.expires_at)
        self.assertEqual(db.add.call_args.args[0].event_type, "transfer.otp.requested")
        db.add.assert_called_once()
        transaction.__aexit__.assert_awaited_once_with(None, None, None)

    async def test_confirmation_retry_never_sends_another_otp(self):
        body, user = self.fixture()
        transfer = SimpleNamespace(id=uuid4(), status="awaiting_otp")
        db, _ = self.database([transfer])
        result = await confirm_transfer(transfer.id, user, db)
        self.assertEqual(result["status"], "awaiting_otp")
        db.add.assert_not_called()

    async def test_expired_confirmation_is_rejected_before_otp(self):
        body, user = self.fixture()
        transfer = SimpleNamespace(id=uuid4(), status="awaiting_confirmation")
        quote = SimpleNamespace(expires_at=datetime.now(timezone.utc)-timedelta(seconds=1))
        db, _ = self.database([transfer, quote])
        with self.assertRaises(HTTPException) as error:
            await confirm_transfer(transfer.id, user, db)
        self.assertEqual(error.exception.status_code, 409)
        db.add.assert_not_called()

    async def test_confirmation_query_filters_owner_and_locks(self):
        body, user = self.fixture()
        db, _ = self.database([None])
        with self.assertRaises(HTTPException):
            await confirm_transfer(uuid4(), user, db)
        statement = db.execute.call_args.args[0]
        self.assertIn(UUID(user["id"]), statement.compile().params.values())
        self.assertIn("FOR UPDATE", str(statement))
