import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID
from cryptography.fernet import Fernet
import aiohttp
import bcrypt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.schemas import Roles
from app.db.redis_client import redis_client
from app.db.session import get_db
from app.models.seller import Seller
from app.services.circuit_breaker import breaker as payment_breaker

bearer_scheme = HTTPBearer()

ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS

AI_AGENT_SCOPES = {
    "catalog:read",
    "orders:read",
    "orders:write",
    "wallet:read",
    "users:read",
    "profile:write",
}


def authenticate_ai_agent(x_service_secret: str = Header(...)) -> str:
    expected_hash = settings.AI_AGENT_SECRET_HASH
    if not expected_hash:
        raise HTTPException(
            status_code=503, detail="Token delegation is not configured"
        )
    presented_hash = hashlib.sha256(x_service_secret.encode()).hexdigest()
    if not hmac.compare_digest(presented_hash, expected_hash):
        raise HTTPException(status_code=401, detail="Invalid service credentials")
    return "ai-agent"


@payment_breaker
async def create_wallet(customer_id: UUID) -> dict:
    url = f"{settings.PAYMENT_BASE_URL}/payment/wallet"
    headers = {
        "SHARED_API_KEY": settings.SERVICE_SHARED_KEY,
        "Content-Type": "application/json",
    }

    async with (
        aiohttp.ClientSession() as session,
        session.post(
            url, json={"customer_id": str(customer_id)}, headers=headers
        ) as response,
    ):
        response.raise_for_status()
        return await response.json()


def get_current_user_dep(table_name):

    async def _get_current_user(
        token: HTTPAuthorizationCredentials = Depends(bearer_scheme),
        db: AsyncSession = Depends(get_db),
    ):

        credentials_exception = HTTPException(
            status_code=401, detail="Invalid or expired token"
        )

        try:
            payload = jwt.decode(
                token.credentials, settings.JWT_PRIVATE_KEY, algorithms=["HS256"]
            )

            if payload.get("type") != "access":
                raise credentials_exception

            user_id = UUID(payload["sub"])

        except (JWTError, ValueError, KeyError):
            raise credentials_exception

        result = await db.execute(select(table_name).where(table_name.id == user_id))

        user = result.scalar_one_or_none()

        if user is None:
            raise credentials_exception

        return user

    return _get_current_user


async def get_admin_user(
    current_user: Seller = Depends(get_current_user_dep(Seller)),
) -> Seller:

    if current_user.role != Roles.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    return current_user


def _build_token(
    user, token_type: str, expires_delta: timedelta, extra: dict | None = None
) -> str:

    now = datetime.now(timezone.utc)

    role = getattr(user, "role", None)

    payload = {
        **(extra or {}),
        "sub": str(user.id),
        "email": user.email,
        "role": role.value if role is not None else "buyer",
        "is_verified": bool(getattr(user, "is_verified", False)),
        "iat": now,
        "exp": now + expires_delta,
        "type": token_type,
    }

    return jwt.encode(payload, settings.JWT_PRIVATE_KEY, algorithm="HS256")


async def issue_access_token(user) -> str:

    return _build_token(user, "access", timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))


DELEGATED_TOKEN_EXPIRE_SECONDS = 300


def issue_delegated_token(user, scopes: list[str], actor: str) -> str:
    """Short-lived access token minted for a trusted internal service acting on behalf of `user`.



    It is a normal access token (type="access") so every service accepts it, plus:

      scope: what the actor asked for (informational until downstream services enforce it)

      act:   RFC 8693 actor claim - who is acting for the user

    No `aud` claim on purpose: python-jose rejects tokens carrying `aud` unless the

    verifier passes an audience, and the existing services don't.

    """

    return _build_token(
        user,
        "access",
        timedelta(seconds=DELEGATED_TOKEN_EXPIRE_SECONDS),
        extra={"scope": " ".join(scopes), "act": {"sub": actor}},
    )


async def get_tokens(user):

    access = await issue_access_token(user)

    refresh = await issue_refresh_token()

    redis_client.set(
        f"refresh:{user.id}", hash_token(refresh), ex=REFRESH_TOKEN_EXPIRE_DAYS * 86400
    )

    return {"access_token": access, "refresh_token": refresh}


async def issue_refresh_token() -> str:

    return secrets.token_urlsafe(64)


def hash_password(password: str) -> str:

    password_bytes = password.encode("utf-8")

    salt = bcrypt.gensalt()

    hashed = bcrypt.hashpw(password_bytes, salt)

    return hashed.decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:

    password_bytes = password.encode("utf-8")

    hashed_bytes = hashed_password.encode("utf-8")

    return bcrypt.checkpw(password_bytes, hashed_bytes)


def hash_token(token: str) -> str:

    return hashlib.sha256(token.encode()).hexdigest()


async def cache_refresh_tokens(user, refresh_token: str):

    key = f"refresh:{user.id}"

    stored_hash = redis_client.get(key)

    if not stored_hash:
        raise Exception("Refresh token has expired")

    if stored_hash != hash_token(refresh_token):
        raise Exception("Invalid refresh token")

    new_access_token = await issue_access_token(user)

    new_refresh_token = await issue_refresh_token()

    redis_client.set(
        key,
        hash_token(new_refresh_token),
        ex=REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return {
        "access_token": new_access_token,
        "refresh_token": new_refresh_token,
    }


def _fernet() -> Fernet:
    if not settings.LLM_API_KEY_ENCRYPTION_KEY:
        raise HTTPException(status_code=503, detail="LLM key storage is not configured")
    try:
        return Fernet(settings.LLM_API_KEY_ENCRYPTION_KEY.encode())
    except Exception as error:
        raise HTTPException(status_code=503, detail="LLM key storage is misconfigured") from error