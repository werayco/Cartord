import secrets
from datetime import timedelta
from fastapi import HTTPException
from app.core.config import settings
from app.db.redis_client import redis_client
from app.models.outbox import OutboxEvent


TOKEN_TTL_SECONDS = int(timedelta(minutes=15).total_seconds())

async def request_verification(user, role: str, db) -> None:
    if user.is_verified:
        return

    token = secrets.token_urlsafe(48)
    redis_client.setex(
        f"email-verification:{token}",
        TOKEN_TTL_SECONDS,
        f"{role}:{user.id}:{user.email}",
    )
    verification_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={token}"
    db.add(
        OutboxEvent(
            event_type="account.verification.requested",
            aggregate_id=str(user.id),
            payload={
                "email": user.email,
                "username": user.username,
                "role": role,
                "verification_url": verification_url,
            },
        )
    )
    await db.commit()


async def verify_email(token: str, models: dict, db):
    value = redis_client.get(f"email-verification:{token}")
    if not value or value.count(":") < 2:
        raise HTTPException(status_code=400, detail="This verification link is invalid or expired.")

    role, user_id, email = value.split(":", 2)
    model = models.get(role)
    if model is None:
        raise HTTPException(status_code=400, detail="Invalid verification link.")

    from uuid import UUID
    from sqlalchemy import select

    result = await db.execute(select(model).where(model.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Account not found.")

    if user.email != email:
        raise HTTPException(status_code=400, detail="Your email has changed. Request a new verification link.")

    user.is_verified = True
    await db.commit()
    redis_client.delete(f"email-verification:{token}")
    return {"message": "Your email has been verified successfully.", "role": role}
