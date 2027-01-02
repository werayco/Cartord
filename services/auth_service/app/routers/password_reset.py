from fastapi import APIRouter, status
from app.core.schemas import PasswordResetRequest, PasswordResetConfirm
from app.db.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from app.models.buyer import Buyer
from app.models.seller import Seller
from app.services.email_verification import verify_email
from app.services.password_reset import request_reset, complete_reset

password_reset_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@password_reset_router.get("/verify-email")
async def verify_account_email(token: str, db: AsyncSession = Depends(get_db)):
    return await verify_email(token, {"buyer": Buyer, "seller": Seller}, db)


@password_reset_router.post(
    "/request-password-reset", status_code=status.HTTP_202_ACCEPTED
)
async def request_password_reset(
    payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)
):
    return await request_reset(payload, db)


@password_reset_router.post("/reset-password")
async def reset_password(payload: PasswordResetConfirm, db: AsyncSession = Depends(get_db)):
    return await complete_reset(payload, db)
