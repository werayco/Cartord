import contextvars
import json
import unittest
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.schemas import VerifyOTP


class ConsumerLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def worker(self):
        with patch("confluent_kafka.Consumer"), patch("confluent_kafka.Producer"), patch(
            "opentelemetry.instrumentation.confluent_kafka.ConfluentKafkaInstrumentor"
        ):
            from app.kafka import consumer as module
            worker = module.KafkaConsumer()
        worker.consumer = MagicMock()
        worker.dlq_producer = MagicMock()
        return module, worker

    async def test_registration_commits_offset_only_after_wallet_is_saved(self):
        for role in ("buyer", "seller"):
            for id_field in ("customer_id", "user_id"):
                with self.subTest(role=role, id_field=id_field):
                    module, worker = self.worker()
                    owner = uuid4()
                    message = MagicMock()
                    message.error.return_value = None
                    message.topic.return_value = "auth"
                    message.headers.return_value = [("eventType", (role + ".registered").encode())]
                    message.value.return_value = json.dumps({id_field: str(owner)}).encode()

                    def poll(timeout):
                        worker.stop()
                        return message

                    worker.consumer.poll.side_effect = poll
                    db = MagicMock()
                    result = MagicMock()
                    result.scalar_one_or_none.return_value = None
                    db.execute = AsyncMock(return_value=result)
                    db.commit = AsyncMock()
                    db.rollback = AsyncMock()

                    def acknowledge(msg):
                        db.commit.assert_awaited_once()
                        wallet = db.add.call_args.args[0]
                        self.assertEqual(getattr(wallet, "customer_id" if role == "buyer" else "seller_id"), owner)

                    worker.consumer.commit.side_effect = acknowledge
                    with patch.object(module, "AsyncSessionLocal") as sessions:
                        sessions.return_value.__aenter__ = AsyncMock(return_value=db)
                        sessions.return_value.__aexit__ = AsyncMock(return_value=False)
                        await worker.consume()
                    worker.consumer.commit.assert_called_once_with(message)
                    worker.dlq_producer.produce.assert_not_called()

    async def test_missing_registration_id_is_dead_lettered_before_acknowledgement(self):
        module, worker = self.worker()
        message = MagicMock()
        message.error.return_value = None
        message.topic.return_value = "auth"
        message.headers.return_value = [("eventType", b"seller.registered")]
        message.value.return_value = b'{}'

        def poll(timeout):
            worker.stop()
            return message

        sequence = []
        worker.consumer.poll.side_effect = poll
        worker.consumer.commit.side_effect = lambda msg: sequence.append("acknowledged")
        with patch.object(module, "AsyncSessionLocal") as sessions, patch.object(
            worker, "_send_to_dlq", side_effect=lambda *args: sequence.append("dead-lettered")
        ), self.assertLogs(module.logger):
            sessions.return_value.__aenter__ = AsyncMock()
            sessions.return_value.__aexit__ = AsyncMock(return_value=False)
            await worker.consume()
        self.assertEqual(sequence, ["dead-lettered", "acknowledged"])

    async def test_poll_and_close_share_context(self):
        _, worker = self.worker()
        current = contextvars.ContextVar("test_consumer_context")
        tokens = []

        def poll(timeout):
            tokens.append(current.set("active"))
            worker.stop()
            return None

        worker.consumer.poll.side_effect = poll
        worker.consumer.close.side_effect = lambda: current.reset(tokens.pop())
        await worker.consume()
        self.assertEqual(tokens, [])
        worker.consumer.close.assert_called_once()

    async def test_invalid_otp_commits_only_after_dlq_delivery(self):
        for delivered in (True, False):
            with self.subTest(delivered=delivered):
                module, worker = self.worker()
                message = MagicMock()
                message.error.return_value = None
                message.topic.return_value = "chat"
                message.partition.return_value = 0
                message.offset.return_value = 29
                message.headers.return_value = [("eventType", b"transfer.initiate.requested")]
                message.value.return_value = b'{"idempotency_key":"old-event"}'

                def poll(timeout):
                    worker.stop()
                    return message

                async def invalid_event(event, db):
                    VerifyOTP(otp="")

                def produce(**kwargs):
                    kwargs["on_delivery"](None if delivered else RuntimeError("broker down"), None)

                worker.consumer.poll.side_effect = poll
                worker.dlq_producer.produce.side_effect = produce
                worker.dlq_producer.flush.return_value = 0
                with patch.object(module, "AsyncSessionLocal") as sessions, patch.object(
                    module.PaymentProcessorController, "process_transfer_request", side_effect=invalid_event
                ), patch.object(module.asyncio, "sleep", new=AsyncMock()), self.assertLogs(module.logger):
                    sessions.return_value.__aenter__ = AsyncMock()
                    sessions.return_value.__aexit__ = AsyncMock(return_value=False)
                    await worker.consume()
                worker.dlq_producer.produce.assert_called_once()
                if delivered:
                    worker.consumer.commit.assert_called_once_with(message)
                    worker.consumer.seek.assert_not_called()
                else:
                    worker.consumer.commit.assert_not_called()
                    worker.consumer.seek.assert_called_once()

    def test_dlq_timeout_does_not_acknowledge_delivery(self):
        module, worker = self.worker()
        worker.dlq_producer.flush.return_value = 1
        with self.assertLogs(module.logger), self.assertRaises(RuntimeError):
            worker._send_to_dlq("chat", None, b"{}", "Invalid event")
