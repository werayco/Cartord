import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from fastapi import HTTPException
from jose import JWTError, jwt
from redis.exceptions import RedisError
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.utils import hash_password
from app.db.redis_client import redis_client
from app.models.buyer import Buyer
from app.models.outbox import OutboxEvent
from app.models.password_reset import PasswordReset
from app.models.seller import Seller

AUDIENCE = "cartord-password-reset"
MESSAGE = "If an account exists for that email, reset instructions will be sent."
MODELS = {"buyer": Buyer, "seller": Seller}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def invalid_token():
    return HTTPException(status_code=400, detail="This reset link is invalid or expired. Request a new one.")


def decode_reset_token(token):
    try:
        claims = jwt.decode(
            token, settings.JWT_PRIVATE_KEY, algorithms=["HS256"],
            audience=AUDIENCE, issuer="cartord-auth",
            options={"require_exp": True, "require_iat": True, "require_sub": True, "require_jti": True, "require_aud": True, "require_iss": True},
        )
        if claims.get("type") != "password_reset" or claims.get("purpose") != "password_reset" or claims.get("role") not in MODELS:
            raise invalid_token()
        UUID(claims["sub"])
        if not claims.get("jti") or not claims.get("email"):
            raise invalid_token()
        return claims
    except (JWTError, ValueError, KeyError, TypeError):
        raise invalid_token()


async def request_reset(payload, db):
    email = payload.email.strip().lower()
    cooldown = "password-reset-request:" + digest(payload.role + ":" + email)
    try:
        allowed = redis_client.set(cooldown, "1", nx=True, ex=60)
    except RedisError:
        raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable. Try again shortly.")
    if not allowed:
        return {"message": MESSAGE}
    try:
        model = MODELS[payload.role]
        result = await db.execute(select(model).where(func.lower(model.email) == email).with_for_update())
        user = result.scalar_one_or_none()
        if user is None:
            await db.rollback()
            return {"message": MESSAGE}
        base = settings.FRONTEND_BASE_URL.rstrip("/")
        parsed = urlsplit(base)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable.")
        now = datetime.now(timezone.utc)
        expires = now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        token = jwt.encode({
            "sub": str(user.id), "role": payload.role, "email": user.email,
            "jti": secrets.token_urlsafe(32), "type": "password_reset", "purpose": "password_reset",
            "aud": AUDIENCE, "iss": "cartord-auth", "iat": now, "exp": expires,
        }, settings.JWT_PRIVATE_KEY, algorithm="HS256")
        record = await db.get(PasswordReset, (user.id, payload.role))
        if record is None:
            record = PasswordReset(user_id=user.id, role=payload.role)
            db.add(record)
        record.token_hash = digest(token)
        record.password_hash = digest(user.password)
        record.expires_at = expires
        db.add(OutboxEvent(
            event_type="password.reset.requested", aggregate_id=str(user.id),
            payload={"email": user.email, "reset_url": base + "/reset-password?" + urlencode({"token": token}), "expires_in_minutes": settings.PASSWORD_RESET_EXPIRE_MINUTES},
        ))
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return {"message": MESSAGE}


async def complete_reset(payload, db):
    claims = decode_reset_token(payload.token)
    try:
        model = MODELS[claims["role"]]
        result = await db.execute(select(model).where(model.id == UUID(claims["sub"])).with_for_update())
        user = result.scalar_one_or_none()
        record = await db.get(PasswordReset, (UUID(claims["sub"]), claims["role"]), populate_existing=True)
        if user is None or record is None:
            raise invalid_token()
        if user.email != claims["email"] or record.expires_at <= datetime.now(timezone.utc):
            raise invalid_token()
        if not hmac.compare_digest(record.token_hash, digest(payload.token)) or not hmac.compare_digest(record.password_hash, digest(user.password)):
            raise invalid_token()
        user.password = await run_in_threadpool(hash_password, payload.new_password)
        try:
            redis_client.delete(f"refresh:{user.id}")
        except RedisError:
            raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable. Try again shortly.")
        await db.delete(record)
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return {"message": "Your password has been reset. Sign in with your new password."}
