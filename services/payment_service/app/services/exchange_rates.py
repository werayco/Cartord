import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import aiohttp
from sqlalchemy import text
from app.models.exchange_rate import ExchangeRate

class RateError(ValueError):
    """Safe message: never include provider URLs, response bodies or credentials."""

def validate_rate(payload, now, max_age_hours):
    try:
        if not isinstance(payload, dict):
            raise RateError("Malformed rate response")
        if payload.get("result") != "success" or payload.get("base_code") != "USD":
            raise RateError("Provider did not return a successful USD response")
        raw = payload["conversion_rates"]["NGN"]
        if isinstance(raw, (float, bool)):
            raise RateError("Rate must be parsed directly as Decimal")
        rate = Decimal(raw)
        stamp = payload["time_last_update_unix"]
        if isinstance(stamp, bool) or not isinstance(stamp, int):
            raise RateError("Invalid provider timestamp")
        updated = datetime.fromtimestamp(stamp, timezone.utc)
        if not rate.is_finite() or not Decimal("0") < rate < Decimal("10000000000"):
            raise RateError("Invalid or out-of-range rate")
        rate = rate.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
        if rate <= 0:
            raise RateError("Rate rounds to zero")
        if updated > now or now - updated > timedelta(hours=max_age_hours):
            raise RateError("Provider rate is stale or future-dated")
        return rate, updated
    except (KeyError, TypeError, InvalidOperation, OverflowError, OSError):
        raise RateError("Malformed rate response") from None


def check_jump(rate, previous, max_jump):
    if previous is not None and abs(rate / previous - Decimal("1")) > max_jump:
        raise RateError("Rate jump exceeds configured limit; previous rate retained")


async def fetch_payload(api_key, timeout_seconds=10, attempts=3):
    if not api_key:
        raise RateError("EXCHANGE_RATE_API_KEY is not configured")
    url = f"https://v6.exchangerate-api.com/v6/{api_key}/latest/USD"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout_seconds)) as client:
        for attempt in range(attempts):
            try:
                async with client.get(url, allow_redirects=False) as response:
                    if response.status == 429 or response.status >= 500:
                        if attempt + 1 == attempts:
                            raise RateError("Rate provider unavailable after bounded retries")
                    elif response.status != 200:
                        raise RateError("Rate provider rejected the request")
                    else:
                        body = bytearray()
                        while True:
                            chunk = await response.content.read(min(8192, 65537 - len(body)))
                            if not chunk:
                                break
                            body.extend(chunk)
                            if len(body) > 65536:
                                raise RateError("Rate response too large")
                        try:
                            return json.loads(body, parse_float=Decimal)
                        except (ValueError, UnicodeError):
                            raise RateError("Invalid rate response JSON") from None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt + 1 == attempts:
                    raise RateError("Rate provider connection failed") from None
            await asyncio.sleep(2 ** attempt)
    raise RateError("Rate fetch failed")


async def save_rate(db, rate, updated, now, max_jump):
    async with db.begin():
        await db.execute(text("SELECT pg_advisory_xact_lock(76304129)"))
        row = await db.get(ExchangeRate, ("USD", "NGN"), populate_existing=True)
        check_jump(rate, row.rate if row else None, max_jump)
        if row and updated < row.source_updated_at:
            raise RateError("Provider timestamp moved backwards")
        if row and updated == row.source_updated_at and rate != row.rate:
            raise RateError("Provider changed rate without updating timestamp")
        if row is None:
            row = ExchangeRate(base="USD", quote="NGN")
            db.add(row)
        row.rate, row.source_updated_at, row.fetched_at = rate, updated, now


def snapshot(row, now, max_age_hours):
    unavailable = {"base": "USD", "quote": "NGN", "rate": None, "available": False,
                   "fetched_at": None, "source_updated_at": None, "expires_at": None}
    if row is None:
        return unavailable
    expires = min(row.fetched_at, row.source_updated_at) + timedelta(hours=max_age_hours)
    if (not row.rate.is_finite() or row.rate <= 0 or now > expires
            or row.fetched_at > now or row.source_updated_at > now):
        return unavailable
    return {"base": row.base, "quote": row.quote, "rate": str(row.rate), "available": True,
            "fetched_at": row.fetched_at.isoformat(), "source_updated_at": row.source_updated_at.isoformat(),
            "expires_at": expires.isoformat()}


def convert_ngn(amount: Decimal, currency: str, rate: Decimal | None):
    if not amount.is_finite():
        raise RateError("Amount must be finite")
    currency = "USD" if currency == "USD" and rate is not None else "NGN"
    value = amount / rate if currency == "USD" else amount
    return {"ngn_amount": format(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f"),
            "currency": currency,
            "amount": format(value.quantize(Decimal("0.0001" if currency == "USD" else "0.01"), rounding=ROUND_HALF_UP), "f")}


async def wallet_display(db, amount, currency, max_age_hours):
    from app.services.exchange_rate_cache import read_cached_rate, cache_rate

    info = snapshot(None, datetime.now(timezone.utc), max_age_hours)
    if currency == "USD":
        cached = await read_cached_rate(max_age_hours)
        if cached is not None:
            info = cached
        else:
            row = await db.get(ExchangeRate, ("USD", "NGN"))
            info = snapshot(row, datetime.now(timezone.utc), max_age_hours)
            await cache_rate(info)
    converted = convert_ngn(amount, currency, Decimal(info["rate"]) if info["available"] else None)
    return {"amount": converted["amount"], "currency": converted["currency"],
            "approximate": converted["currency"] == "USD", "rate": info["rate"],
            "source_updated_at": info["source_updated_at"], "expires_at": info["expires_at"]}
