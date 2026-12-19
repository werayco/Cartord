from fastapi import APIRouter, status
from app.core.schemas import PasswordResetRequest
from app.db.session import get_db
from app.models.outbox import OutboxEvent
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from app.models.buyer import Buyer
from app.models.seller import Seller
from app.services.email_verification import verify_email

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
    db.add(
        OutboxEvent(
            event_type="password.reset.requested",
            aggregate_id=payload.email,
            payload={"email": payload.email, "reset_url": "/forgot-password"},
        )
    )
    await db.commit()
    return {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
