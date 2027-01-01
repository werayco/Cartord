import os
import unittest
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.preference_schemas import PreferenceUpdate


class SellerPreferenceValidationTests(unittest.TestCase):
    def test_optional_questions(self):
        self.assertEqual(PreferenceUpdate(expected_revision=0).preferences.categories, [])

    def test_reject_invalid_input(self):
        for body in (
            {"user_id": str(uuid4())}, {"current_step": 6}, {"preferred_name": "x" * 81},
            {"currency": "dollars"}, {"preferences": {"categories": ["unknown"]}},
            {"preferences": {"favorite_brands": ["x"] * 21}},
            {"currency": "NGN", "preferences": {"budget_min": 20, "budget_max": 10}},
            {"currency": "EUR"},
        ):
            with self.subTest(body=body), self.assertRaises(ValidationError):
                PreferenceUpdate(expected_revision=0, **body)

    def test_empty_currency_budget_is_ngn_and_exact(self):
        from decimal import Decimal
        value = PreferenceUpdate(expected_revision=0, preferences={"budget_max": "100.01"})
        self.assertEqual(value.currency, "")
        self.assertEqual(value.preferences.budget_max, Decimal("100.01"))
        self.assertEqual(value.preferences.model_dump(mode="json")["budget_max"], "100.01")


@unittest.skipUnless(os.environ.get("ONBOARDING_DB_TESTS"), "Enable isolated PostgreSQL tests explicitly")
class SellerPreferenceApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        cache = patch("app.controllers.preference_controller.invalidate_currency", new=AsyncMock())
        cache.start()
        self.addCleanup(cache.stop)
        recipients = patch("app.controllers.buyer_controller.invalidate_recipient_cache", new=AsyncMock())
        recipients.start()
        self.addCleanup(recipients.stop)
        from app.core.config import settings
        from app.db.session import Base, get_db
        from app.models.seller import Seller
        from app.models.user_preferences import SellerPreferences
        from app.models.outbox import OutboxEvent
        from app.routers.seller_preferences import router, current_seller
        self.schema = "onboarding_test_" + uuid4().hex
        self.engine = create_async_engine(settings.AUTH_DATABASE_URL)
        self.scoped = self.engine.execution_options(schema_translate_map={None: self.schema})
        async with self.scoped.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{self.schema}"'))
            await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[Seller.__table__, SellerPreferences.__table__, OutboxEvent.__table__]))
        self.sessions = async_sessionmaker(self.scoped, expire_on_commit=False)
        async with self.sessions() as db:
            self.seller = Seller(id=uuid4(), email="alex@example.com", name="Alex", username="alex", password="test-only", role="seller")
            self.other = Seller(id=uuid4(), email="sam@example.com", name="Sam", username="sam", password="test-only", role="seller")
            db.add_all([self.seller, self.other])
            await db.commit()
        self.active_user = self.seller
        self.app = FastAPI()
        self.app.include_router(router)
        async def database():
            async with self.sessions() as db:
                yield db
        self.app.dependency_overrides[get_db] = database
        self.auth_dependency = current_seller
        self.app.dependency_overrides[current_seller] = lambda: self.active_user
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        self.path = "/api/v1/auth/seller/preferences"

    async def asyncTearDown(self):
        await self.client.aclose()
        async with self.engine.begin() as conn:
            await conn.execute(text(f'DROP SCHEMA "{self.schema}" CASCADE'))
        await self.engine.dispose()

    async def test_resume_skip_complete_and_edit(self):
        initial = await self.client.get(self.path)
        self.assertEqual(initial.json()["onboarding_status"], "skipped")
        self.assertEqual(initial.headers["cache-control"], "no-store")
        response = await self.client.put(self.path, json={"expected_revision": 0, "preferred_name": "Al", "current_step": 2, "preferences": {"categories": ["books"]}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual((await self.client.get(self.path)).json()["current_step"], 2)
        body = {"expected_revision": 1, "current_step": 2, "onboarding_status": "skipped", "preferences": {"categories": ["books"]}}
        self.assertEqual((await self.client.put(self.path, json=body)).json()["onboarding_status"], "skipped")
        body.update(expected_revision=2, current_step=4, onboarding_status="completed")
        completed = (await self.client.put(self.path, json=body)).json()
        self.assertIsNotNone(completed["completed_at"])
        body.update(expected_revision=3, onboarding_status="in_progress", preferred_name="Alex")
        updated = (await self.client.put(self.path, json=body)).json()
        self.assertEqual(updated["onboarding_status"], "completed")
        self.assertEqual(updated["completed_at"], completed["completed_at"])
        self.assertNotIn("user_id", updated)

    async def test_isolation_and_stale_write(self):
        await self.client.put(self.path, json={"expected_revision": 0, "preferred_name": "Private"})
        self.assertEqual((await self.client.put(self.path, json={"expected_revision": 0})).status_code, 409)
        self.active_user = self.other
        self.assertEqual((await self.client.get(self.path)).json()["preferred_name"], "")
        self.assertEqual((await self.client.put(self.path, json={"expected_revision": 0, "user_id": str(self.seller.id)})).status_code, 422)

    async def test_authentication_required(self):
        del self.app.dependency_overrides[self.auth_dependency]
        self.assertIn((await self.client.get(self.path)).status_code, (401, 403))
        self.assertIn((await self.client.put(self.path, json={"expected_revision": 0})).status_code, (401, 403))

    async def test_delete_seller_cascades(self):
        from app.models.seller import Seller
        from app.models.user_preferences import SellerPreferences
        await self.client.put(self.path, json={"expected_revision": 0})
        async with self.sessions() as db:
            await db.delete(await db.get(Seller, self.seller.id))
            await db.commit()
            self.assertIsNone(await db.get(SellerPreferences, self.seller.id))

    async def test_migration_upgrade_downgrade(self):
        import runpy
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        from sqlalchemy import inspect
        migration = runpy.run_path("alembic/versions/20270101_seller_preferences.py")
        async with self.engine.begin() as conn:
            await conn.execute(text(f'SET LOCAL search_path TO "{self.schema}"'))
            await conn.execute(text(f'DROP TABLE "{self.schema}".seller_preferences'))
            def migrate(sync_conn):
                with Operations.context(MigrationContext.configure(sync_conn)):
                    migration["upgrade"]()
                    self.assertTrue(inspect(sync_conn).has_table("seller_preferences", schema=self.schema))
                    migration["upgrade"]()
                    migration["downgrade"]()
                    self.assertFalse(inspect(sync_conn).has_table("seller_preferences", schema=self.schema))
                    migration["upgrade"]()
            await conn.run_sync(migrate)


    async def test_seller_preferences_persist_and_can_opt_out(self):
        body = {"expected_revision": 0, "preferred_name": "Ray", "country": "Nigeria", "currency": "USD", "preferences": {"city": "Lagos", "email_updates": True, "newsletter": True}, "onboarding_status": "completed"}
        saved = await self.client.put(self.path, json=body)
        self.assertEqual(saved.status_code, 200, saved.text)
        loaded = (await self.client.get(self.path)).json()
        self.assertEqual(loaded["preferred_name"], "Ray")
        self.assertEqual(loaded["currency"], "USD")
        self.assertEqual(loaded["preferences"]["city"], "Lagos")
        self.assertTrue(loaded["preferences"]["newsletter"])
        body.update(expected_revision=1, preferences={"newsletter": False, "email_updates": False})
        saved = await self.client.put(self.path, json=body)
        self.assertFalse(saved.json()["preferences"]["newsletter"])
        self.active_user = self.other
        self.assertFalse((await self.client.get(self.path)).json()["preferences"]["newsletter"])

    async def test_password_signup_enrolls_new_seller(self):
        from app.controllers.seller_controller import SellerController
        from app.core.schemas import RegisterSeller
        from app.models.seller import Seller
        from app.models.user_preferences import SellerPreferences
        with patch("app.controllers.seller_controller.hash_password", return_value="test-only"), patch("app.controllers.seller_controller.request_verification", new=AsyncMock()):
            async with self.sessions() as db:
                await SellerController.register_seller(RegisterSeller(name="New", username="new", email="new@example.com", password="test-only"), db)
                seller = (await db.execute(select(Seller).where(Seller.username == "new"))).scalar_one()
                self.assertEqual((await db.get(SellerPreferences, seller.id)).onboarding_status, "not_started")
