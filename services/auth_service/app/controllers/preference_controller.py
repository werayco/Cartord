from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.core.preference_schemas import PreferenceResponse
from app.services.currency_cache import invalidate_currency


async def get_preferences(user, db, model):
    row = await db.get(model, user.id)
    return PreferenceResponse.model_validate(row) if row else PreferenceResponse()


async def save_preferences(body, user, db, model):
    await db.execute(select(type(user).id).where(type(user).id == user.id).with_for_update())
    row = await db.get(model, user.id, populate_existing=True)
    if body.expected_revision != (row.revision if row else 0):
        raise HTTPException(409, "Preferences changed in another tab. Reload before saving.")
    if row is None:
        row = model(user_id=user.id, revision=0)
        db.add(row)
    row.preferred_name = body.preferred_name
    row.country = body.country
    row.currency = body.currency
    row.preferences = body.preferences.model_dump(mode="json")
    if row.onboarding_status != "completed":
        row.onboarding_status = body.onboarding_status
    row.current_step = body.current_step
    if row.onboarding_status == "completed" and row.completed_at is None:
        row.completed_at = datetime.now(timezone.utc)
    row.revision += 1
    await db.commit()
    await invalidate_currency(user.id)
    await db.refresh(row)
    return PreferenceResponse.model_validate(row)
