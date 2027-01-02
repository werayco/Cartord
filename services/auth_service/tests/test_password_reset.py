import asyncio
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi import HTTPException
from jose import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.schemas import PasswordResetConfirm, PasswordResetRequest, Roles
from app.core.utils import hash_password, verify_password
from app.db.session import Base
from app.models.buyer import Buyer
from app.models.seller import Seller
from app.models.outbox import OutboxEvent
from app.models.password_reset import PasswordReset
from app.services import password_reset as reset


@unittest.skipUnless(os.getenv("PASSWORD_RESET_TEST_DATABASE_URL"), "Requires an isolated reset test database")
class PasswordResetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        url = os.environ["PASSWORD_RESET_TEST_DATABASE_URL"]
        if not url.endswith("/cartord_reset_test"):
            raise RuntimeError("Use the dedicated cartord_reset_test database")
        self.engine = create_async_engine(url)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.engine.begin() as c:
            await c.run_sync(Base.metadata.drop_all)
            await c.run_sync(Base.metadata.create_all)
        self.redis = patch.object(reset, "redis_client").start()
        self.redis.set.return_value = True
        self.addCleanup(patch.stopall)
        self.user_id = uuid4()
        async with self.sessions() as db:
            db.add(Buyer(id=self.user_id, email="reset@example.com", username="reset", name="Reset", password=hash_password("original-password"), shipping_address=""))
            db.add(Seller(id=uuid4(), email="reset@example.com", username="seller", name="Seller", password=hash_password("seller-password"), role=Roles.SELLER))
            await db.commit()

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def issue(self, role="buyer", email="reset@example.com"):
        async with self.sessions() as db:
            result = await reset.request_reset(PasswordResetRequest(email=email, role=role), db)
            rows = (await db.execute(select(OutboxEvent).order_by(OutboxEvent.created_at.desc()))).scalars().all()
            return result, parse_qs(urlsplit(rows[0].payload["reset_url"]).query)["token"][0] if rows else None

    async def redeem(self, token):
        async with self.sessions() as db:
            return await reset.complete_reset(PasswordResetConfirm(token=token, new_password="new-password-123"), db)

    async def test_complete_flow_and_single_use(self):
        _, token = await self.issue()
        claims = reset.decode_reset_token(token)
        self.assertEqual(claims["purpose"], "password_reset")
        self.assertEqual(claims["role"], "buyer")
        async with self.sessions() as db:
            record = await db.get(PasswordReset, (self.user_id, "buyer"))
            self.assertEqual(record.token_hash, reset.digest(token))
            event = (await db.execute(select(OutboxEvent))).scalar_one()
            self.assertTrue(event.payload["reset_url"].startswith(settings.FRONTEND_BASE_URL.rstrip("/") + "/reset-password?token="))
        await self.redeem(token)
        with self.assertRaises(HTTPException): await self.redeem(token)
        async with self.sessions() as db:
            user = await db.get(Buyer, self.user_id)
            self.assertTrue(verify_password("new-password-123", user.password))
            self.assertIsNone(await db.get(PasswordReset, (self.user_id, "buyer")))
        self.redis.delete.assert_called_with(f"refresh:{self.user_id}")

    async def test_unknown_email_and_cooldown_are_generic(self):
        response, token = await self.issue(email="absent@example.com")
        self.assertEqual(response, {"message": reset.MESSAGE})
        self.assertIsNone(token)
        self.redis.set.return_value = False
        response, token = await self.issue()
        self.assertEqual(response, {"message": reset.MESSAGE})
        self.assertIsNone(token)

    async def test_new_request_invalidates_old_link(self):
        _, first = await self.issue()
        _, second = await self.issue()
        with self.assertRaises(HTTPException): await self.redeem(first)
        await self.redeem(second)

    async def test_seller_reset_does_not_change_buyer(self):
        _, token = await self.issue(role="seller")
        await self.redeem(token)
        async with self.sessions() as db:
            buyer = await db.get(Buyer, self.user_id)
            seller = (await db.execute(select(Seller))).scalar_one()
            self.assertTrue(verify_password("original-password", buyer.password))
            self.assertTrue(verify_password("new-password-123", seller.password))

    async def test_concurrent_redemption_only_succeeds_once(self):
        _, token = await self.issue()
        results = await asyncio.gather(self.redeem(token), self.redeem(token), return_exceptions=True)
        self.assertEqual(sum(isinstance(x, dict) for x in results), 1)
        self.assertEqual(sum(isinstance(x, HTTPException) for x in results), 1)

    async def test_invalid_expired_and_access_tokens_are_rejected(self):
        _, token = await self.issue()
        claims = reset.decode_reset_token(token)
        for change in [{"exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, {"type": "access"}, {"purpose": "access"}, {"aud": "another-service"}, {"role": "unknown"}]:
            bad = jwt.encode({**claims, **change}, settings.JWT_PRIVATE_KEY, algorithm="HS256")
            with self.assertRaises(HTTPException): await self.redeem(bad)
        with self.assertRaises(HTTPException): await self.redeem("invalid-token")
        await self.redeem(token)

    async def test_changed_password_invalidates_link(self):
        _, token = await self.issue()
        async with self.sessions() as db:
            user = await db.get(Buyer, self.user_id)
            user.password = hash_password("changed-elsewhere")
            await db.commit()
        with self.assertRaises(HTTPException): await self.redeem(token)

    async def test_failed_commit_preserves_password_and_token(self):
        _, token = await self.issue()
        async with self.sessions() as db:
            with patch.object(db, "commit", side_effect=RuntimeError("test rollback")):
                with self.assertRaises(RuntimeError):
                    await reset.complete_reset(PasswordResetConfirm(token=token, new_password="new-password-123"), db)
        async with self.sessions() as db:
            self.assertTrue(verify_password("original-password", (await db.get(Buyer, self.user_id)).password))
        await self.redeem(token)


class PasswordResetValidationTests(unittest.TestCase):
    def test_password_size(self):
        for password in ["short", "a" * 73, chr(233) * 37]:
            with self.assertRaises(ValueError): PasswordResetConfirm(token="test", new_password=password)
        self.assertEqual(PasswordResetConfirm(token="test", new_password="a" * 72).new_password, "a" * 72)
