from tests import test_finalization_postgres  # Offline settings only.
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.finalization_consumer import KafkaConsumer


class ConsumerTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, handler_error=None, commit_error=None):
        runner = KafkaConsumer()
        consumer = MagicMock()
        message = MagicMock()
        message.error.return_value = None
        consumer.poll.return_value = message
        consumer.commit.return_value = []
        consumer.commit.side_effect = commit_error
        consumer.close.side_effect = runner.stop
        async def handle(_):
            if handler_error:
                raise handler_error
            runner.stop()
        runner.handle = AsyncMock(side_effect=handle)
        with patch("app.services.finalization_consumer.Consumer", return_value=consumer), patch("app.services.finalization_consumer.ConfluentKafkaInstrumentor.instrument_consumer", side_effect=lambda client, **kwargs: client):
            await runner.consume()
        return consumer, message

    async def test_db_failure_never_commits_offset(self):
        consumer, _ = await self.exercise(handler_error=RuntimeError("database unavailable"))
        consumer.commit.assert_not_called()
        consumer.close.assert_called_once()

    async def test_success_acknowledges_exact_message_synchronously(self):
        consumer, message = await self.exercise()
        consumer.commit.assert_called_once_with(message=message, asynchronous=False)

    async def test_offset_commit_failure_closes_for_redelivery(self):
        consumer, _ = await self.exercise(commit_error=RuntimeError("broker unavailable"))
        consumer.close.assert_called_once()
