import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.controllers.seller_controller import SellerController
from app.core.schemas import SellerProfileUpdate
from app.services import email_verification


class SellerProfileTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = SimpleNamespace(id=uuid4(), name="Seller", email="old@example.com", phone_number="123", is_verified=True)
        self.db = SimpleNamespace(execute=AsyncMock(return_value=Mock(scalar_one_or_none=Mock(return_value=None))), commit=AsyncMock(), rollback=AsyncMock(), refresh=AsyncMock())
        self.cache = patch("app.controllers.seller_controller.invalidate_recipient_cache", new=AsyncMock())
        self.cache.start()
        self.addCleanup(self.cache.stop)

    async def test_partial_update_preserves_omitted_fields(self):
        result = await SellerController.update_user(SellerProfileUpdate(name=" New name "), self.db, self.user)
        self.assertEqual(result.name, "New name")
        self.assertEqual(result.email, "old@example.com")
        self.assertTrue(result.is_verified)
        self.db.commit.assert_awaited_once()

    async def test_email_change_requires_verification(self):
        await SellerController.update_user(SellerProfileUpdate(email="new@example.com"), self.db, self.user)
        self.assertFalse(self.user.is_verified)

    async def test_duplicate_email_does_not_mutate_profile(self):
        self.db.execute.return_value.scalar_one_or_none.return_value = object()
        with self.assertRaises(HTTPException) as caught:
            await SellerController.update_user(SellerProfileUpdate(email="taken@example.com"), self.db, self.user)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(self.user.email, "old@example.com")
        self.db.commit.assert_not_awaited()

    async def test_uniqueness_race_rolls_back(self):
        self.db.commit.side_effect = IntegrityError("update", {}, Exception())
        with self.assertRaises(HTTPException) as caught:
            await SellerController.update_user(SellerProfileUpdate(email="taken@example.com"), self.db, self.user)
        self.assertEqual(caught.exception.status_code, 409)
        self.db.rollback.assert_awaited_once()

    async def test_empty_patch_does_not_write(self):
        await SellerController.update_user(SellerProfileUpdate(), self.db, self.user)
        self.db.commit.assert_not_awaited()

    def test_invalid_and_protected_fields_are_rejected(self):
        for data in ({"name": " "}, {"name": None}, {"email": None}, {"email": "invalid"}, {"username": "other"}, {"role": "admin"}, {"is_verified": True}, {"profile_picture_url": "arbitrary"}):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                SellerProfileUpdate(**data)

    async def test_verification_cannot_verify_a_changed_email(self):
        from app.models import Seller

        self.db.execute.return_value.scalar_one_or_none.return_value = self.user
        self.user.is_verified = False
        value = f"seller:{self.user.id}:previous@example.com"
        with patch.object(email_verification.redis_client, "get", return_value=value):
            with self.assertRaises(HTTPException) as caught:
                await email_verification.verify_email("token", {"seller": Seller}, self.db)
        self.assertEqual(caught.exception.status_code, 400)
        self.assertFalse(self.user.is_verified)
        self.db.commit.assert_not_awaited()

    async def test_matching_email_can_be_verified(self):
        from app.models import Seller

        self.db.execute.return_value.scalar_one_or_none.return_value = self.user
        self.user.is_verified = False
        value = f"seller:{self.user.id}:{self.user.email}"
        with patch.object(email_verification.redis_client, "get", return_value=value), patch.object(email_verification.redis_client, "delete"):
            await email_verification.verify_email("token", {"seller": Seller}, self.db)
        self.assertTrue(self.user.is_verified)
        self.db.commit.assert_awaited_once()
