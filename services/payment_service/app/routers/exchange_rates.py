from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import get_current_user
from app.db.session import get_db
from app.models.exchange_rate import ExchangeRate
from app.services.exchange_rates import convert_ngn, snapshot

router = APIRouter(prefix="/api/v1/exchange-rates", tags=["display currency"])


@router.get("")
async def current_rate(response: Response, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    row = await db.get(ExchangeRate, ("USD", "NGN"))
    return snapshot(row, datetime.now(timezone.utc), settings.EXCHANGE_RATE_MAX_AGE_HOURS)


class Conversion(BaseModel):
    amount_ngn: Decimal = Field(ge=0, max_digits=18, decimal_places=2, allow_inf_nan=False)
    currency: str = Field(default="NGN", max_length=3)


@router.post("/convert")
async def convert(body: Conversion, response: Response, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    row = await db.get(ExchangeRate, ("USD", "NGN"))
    info = snapshot(row, datetime.now(timezone.utc), settings.EXCHANGE_RATE_MAX_AGE_HOURS)
    return {**convert_ngn(body.amount_ngn, body.currency, Decimal(info["rate"]) if info["available"] else None),
            "expires_at": info["expires_at"], "approximate": body.currency == "USD" and info["available"]}
