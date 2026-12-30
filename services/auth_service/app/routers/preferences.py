from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.preference_schemas import PreferenceResponse, PreferenceUpdate
from app.core.utils import get_current_user_dep
from app.db.session import get_db
from app.models.buyer import Buyer
from app.models.user_preferences import UserPreferences
from app.services.currency_cache import invalidate_currency

router = APIRouter(prefix="/api/v1/auth/buyer/preferences", tags=["preferences"])
current_buyer = get_current_user_dep(Buyer)


@router.get("", response_model=PreferenceResponse)
async def get_preferences(response: Response, user: Buyer = Depends(current_buyer), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    row = await db.get(UserPreferences, user.id)
    # Existing customers can opt in from Settings without an unexpected redirect.
    return PreferenceResponse.model_validate(row) if row else PreferenceResponse()


@router.put("", response_model=PreferenceResponse)
async def save_preferences(body: PreferenceUpdate, response: Response, user: Buyer = Depends(current_buyer), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    # Serialize writes (including initial creation) for this buyer only.
    await db.execute(select(Buyer.id).where(Buyer.id == user.id).with_for_update())
    row = await db.get(UserPreferences, user.id, populate_existing=True)
    if body.expected_revision != (row.revision if row else 0):
        raise HTTPException(409, "Preferences changed in another tab. Reload before saving.")
    if row is None:
        row = UserPreferences(user_id=user.id, revision=0)
        db.add(row)
    row.preferred_name = body.preferred_name
    row.country = body.country
    row.currency = body.currency
    row.preferences = body.preferences.model_dump(mode="json")
    # Editing an already completed profile must not trigger onboarding again.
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
