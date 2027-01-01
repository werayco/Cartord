import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.controllers import google_oauth_controller as google
from app.models.outbox import OutboxEvent


class GoogleRegistrationEventTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_buyer_and_seller_publish_payment_compatible_account_id(self):
        for role, model in (("buyer", google.Buyer), ("seller", google.Seller)):
            with self.subTest(role=role):
                rows = []
                result = MagicMock()
                result.scalar_one_or_none.return_value = None
                db = MagicMock()
                db.execute = AsyncMock(return_value=result)
                db.add.side_effect = rows.append
                db.commit = AsyncMock()

                async def flush():
                    next(row for row in rows if isinstance(row, model)).id = uuid4()

                db.flush = AsyncMock(side_effect=flush)
                with patch.object(google, "hash_password", return_value="test-only"), patch.object(
                    google, "get_tokens", new=AsyncMock(return_value={})
                ):
                    await google.login_or_create(
                        {"email": "new@example.com", "name": "Test account"}, role, db
                    )
                user = next(row for row in rows if isinstance(row, model))
                event = next(row for row in rows if isinstance(row, OutboxEvent))
                self.assertEqual(event.event_type, role + ".registered")
                self.assertEqual(event.aggregate_id, str(user.id))
                self.assertEqual(event.payload["customer_id"], str(user.id))
                self.assertEqual(event.payload["user_id"], str(user.id))
                self.assertEqual(event.payload["source"], "google")
                db.commit.assert_awaited_once()
