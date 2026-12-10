from fastapi import APIRouter, status
from app.core.schemas import PasswordResetRequest

password_reset_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

@password_reset_router.post("/request-password-reset", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(payload: PasswordResetRequest):
    return {"message": "If an account exists for that email, reset instructions will be sent."}
