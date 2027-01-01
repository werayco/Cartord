import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from app.controllers import profile_picture_controller as controller


class ProfilePictureTests(unittest.IsolatedAsyncioTestCase):
    async def test_role_scoped_intents(self):
        payload = SimpleNamespace(content_type="image/png", file_size=100)
        with patch.object(controller.profile_picture_storage, "create_upload_url", new=AsyncMock(return_value="upload")):
            for role in ("buyer", "seller"):
                result = await controller.create_profile_picture_upload(payload, SimpleNamespace(id="owner"), role)
                self.assertTrue(result["object_key"].startswith(f"profile-pictures/{role}/owner/"))

    async def test_rejects_invalid_upload_metadata(self):
        for content_type, size in (("text/html", 10), ("image/png", 0), ("image/png", controller.settings.PROFILE_PICTURE_MAX_SIZE_BYTES + 1)):
            with self.assertRaises(HTTPException):
                await controller.create_profile_picture_upload(SimpleNamespace(content_type=content_type, file_size=size), SimpleNamespace(id="owner"), "seller")

    async def test_completion_requires_owner_and_role(self):
        db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock())
        for key in ("profile-pictures/seller/other/photo.png", "profile-pictures/buyer/owner/photo.png"):
            with self.assertRaises(HTTPException):
                await controller.complete_profile_picture_upload(SimpleNamespace(content_type="image/png", file_size=100, object_key=key), SimpleNamespace(id="owner"), db, "seller")
        db.commit.assert_not_awaited()

    async def test_verified_upload_saves_url(self):
        user = SimpleNamespace(id="owner", profile_picture_url=None)
        db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock())
        payload = SimpleNamespace(content_type="image/png", file_size=100, object_key="profile-pictures/seller/owner/photo.png")
        with patch.object(controller.profile_picture_storage, "verify", new=AsyncMock()) as verify, patch.object(controller.profile_picture_storage, "public_url", return_value="https://images.example/photo.png"):
            result = await controller.complete_profile_picture_upload(payload, user, db, "seller")
        verify.assert_awaited_once_with(payload.object_key, "image/png", 100)
        self.assertEqual(result.profile_picture_url, "https://images.example/photo.png")
        db.commit.assert_awaited_once()

    async def test_failed_verification_does_not_save(self):
        user = SimpleNamespace(id="owner", profile_picture_url="old")
        db = SimpleNamespace(commit=AsyncMock(), refresh=AsyncMock())
        payload = SimpleNamespace(content_type="image/png", file_size=100, object_key="profile-pictures/seller/owner/photo.png")
        with patch.object(controller.profile_picture_storage, "verify", new=AsyncMock(side_effect=controller.InvalidProfilePicture("Size mismatch"))):
            with self.assertRaises(HTTPException):
                await controller.complete_profile_picture_upload(payload, user, db, "seller")
        self.assertEqual(user.profile_picture_url, "old")
        db.commit.assert_not_awaited()
