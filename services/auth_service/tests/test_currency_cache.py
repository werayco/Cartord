import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from redis.exceptions import ConnectionError
from app.services import currency_cache


class CurrencyCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalidates_only_updated_user(self):
        user = uuid4()
        with patch.object(currency_cache.rate_limit_redis, "delete", new=AsyncMock()) as delete:
            await currency_cache.invalidate_currency(user)
        delete.assert_awaited_once_with(f"cartord:user:display-currency:v1:{user}")

    async def test_redis_failure_is_best_effort(self):
        with patch.object(currency_cache.rate_limit_redis, "delete", new=AsyncMock(side_effect=ConnectionError("test-only"))):
            await currency_cache.invalidate_currency(uuid4())

    async def test_preference_save_invalidates_after_commit(self):
        from types import SimpleNamespace
        from app.routers import preferences
        from app.core.preference_schemas import PreferenceUpdate
        from fastapi import Response
        user = SimpleNamespace(id=uuid4())
        async def refresh(row):
            row.schema_version = 1
        db = SimpleNamespace(get=AsyncMock(return_value=None), execute=AsyncMock(),
                             commit=AsyncMock(), refresh=AsyncMock(side_effect=refresh), add=lambda row: None)
        async def invalidate(user_id):
            db.commit.assert_awaited_once()
            self.assertEqual(user_id, user.id)
        with patch.object(preferences, "invalidate_currency", new=AsyncMock(side_effect=invalidate)) as invalidation:
            await preferences.save_preferences(PreferenceUpdate(expected_revision=0, currency="USD"), Response(), user, db)
        invalidation.assert_awaited_once()
