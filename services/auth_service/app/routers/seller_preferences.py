from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers import preference_controller
from app.core.preference_schemas import PreferenceResponse, PreferenceUpdate
from app.core.utils import get_current_user_dep
from app.db.session import get_db
from app.models.seller import Seller
from app.models.user_preferences import SellerPreferences

router = APIRouter(prefix="/api/v1/auth/seller/preferences", tags=["preferences"])
current_seller = get_current_user_dep(Seller)


@router.get("", response_model=PreferenceResponse)
async def get_preferences(response: Response, user: Seller = Depends(current_seller), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await preference_controller.get_preferences(user, db, SellerPreferences)


@router.put("", response_model=PreferenceResponse)
async def save_preferences(body: PreferenceUpdate, response: Response, user: Seller = Depends(current_seller), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await preference_controller.save_preferences(body, user, db, SellerPreferences)
