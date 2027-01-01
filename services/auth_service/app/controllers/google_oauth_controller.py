import secrets
from typing import Any
from urllib.parse import urlencode

import aiohttp
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.schemas import Roles
from app.core.utils import get_tokens, hash_password
from app.db.redis_client import redis_client
from app.models.buyer import Buyer
from app.models.outbox import OutboxEvent
from app.models.seller import Seller

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def authorization_url(role: str) -> str:
    if role not in {"buyer", "seller"}:
        raise HTTPException(status_code=400, detail="role must be buyer or seller")
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured")
    state = secrets.token_urlsafe(32)
    redis_client.setex(f"google_oauth_state:{state}", 600, role)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}"


async def exchange_code(code: str) -> dict[str, Any]:
    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        ) as response:
            payload = await response.json()
            if response.status >= 400:
                raise HTTPException(
                    status_code=502, detail="Google token exchange failed"
                )
        access_token = payload.get("access_token")
        if not access_token:
            raise HTTPException(
                status_code=502, detail="Google did not return an access token"
            )
        async with session.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        ) as response:
            profile = await response.json()
            if response.status >= 400:
                raise HTTPException(
                    status_code=502, detail="Google profile lookup failed"
                )
    if not profile.get("email") or not profile.get("email_verified", False):
        raise HTTPException(
            status_code=400, detail="Google account email is not verified"
        )
    return profile


async def login_or_create(
    profile: dict[str, Any], role: str, db: AsyncSession
) -> dict[str, Any]:
    email = profile["email"].lower()
    model = Buyer if role == "buyer" else Seller
    result = await db.execute(select(model).where(model.email == email))
    user = result.scalar_one_or_none()
    created = user is None
    if user is None:
        base = (email.split("@", 1)[0] or "google-user")[:40]
        username = base
        suffix = 0
        while (
            await db.execute(select(model).where(model.username == username))
        ).scalar_one_or_none():
            suffix += 1
            username = f"{base[:32]}-{suffix}"
        values = {
            "email": email,
            "name": profile.get("name") or username,
            "username": username,
            "password": hash_password(secrets.token_urlsafe(32)),
            "profile_picture_url": profile.get("picture"),
            "is_verified": True,
        }
        if role == "buyer":
            values["shipping_address"] = ""
        else:
            values["role"] = Roles.SELLER
        user = model(**values)
        db.add(user)
    else:
        user.name = profile.get("name") or user.name
        user.profile_picture_url = profile.get("picture") or user.profile_picture_url
        user.is_verified = True
    await db.flush()
    if created:
        if role == "buyer":
            from app.models.user_preferences import UserPreferences
            db.add(UserPreferences(user_id=user.id))
        else:
            from app.models.user_preferences import SellerPreferences
            db.add(SellerPreferences(user_id=user.id))
        db.add(
            OutboxEvent(
                event_type=f"{role}.registered",
                aggregate_id=str(user.id),
                payload={
                    "customer_id": str(user.id),
                    "user_id": str(user.id),
                    "email": email,
                    "name": user.name,
                    "source": "google",
                },
            )
        )
    await db.commit()
    return {
        **(await get_tokens(user)),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "username": user.username,
            "role": role,
            "profile_picture_url": user.profile_picture_url,
        },
    }
