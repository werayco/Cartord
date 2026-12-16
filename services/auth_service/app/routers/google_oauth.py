from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.google_oauth_controller import (
    authorization_url,
    exchange_code,
    login_or_create,
)
from app.core.config import settings
from app.db.session import get_db
from app.db.redis_client import redis_client

google_oauth_router = APIRouter(prefix="/api/v1/auth/google", tags=["google-oauth"])


@google_oauth_router.get("/login")
async def google_login(role: str = Query("buyer")):
    return RedirectResponse(authorization_url(role))


@google_oauth_router.get("/callback")
async def google_callback(
    code: str,
    state: str,
    db: AsyncSession = Depends(get_db),
):
    role = redis_client.get(f"google_oauth_state:{state}")
    redis_client.delete(f"google_oauth_state:{state}")
    if role not in {"buyer", "seller"}:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state")
    profile = await exchange_code(code)
    result = await login_or_create(profile, role, db)
    # Keep tokens in the URL fragment so the browser sends neither token to the
    # frontend server in the HTTP request nor exposes them in the referrer.
    frontend_url = settings.FRONTEND_BASE_URL.rstrip("/") + "/auth/google/callback"
    fragment = urlencode(
        {
            "access_token": result["access_token"],
            "refresh_token": result["refresh_token"],
        }
    )
    return RedirectResponse(f"{frontend_url}#{fragment}")
