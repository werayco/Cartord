"""Best-effort cache for public rates only, never balances or converted wallets."""
import asyncio
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from redis.exceptions import RedisError

from app.services.rate_limit_redis import rate_limit_redis as rate_cache

logger = logging.getLogger(__name__)
CACHE_KEY = "cartord:payment:exchange-rate:v1:USD:NGN"
CACHE_TTL_SECONDS = 300
CACHE_TIMEOUT_SECONDS = 0.25


async def read_cached_rate(max_age_hours):
    from app.services.exchange_rates import snapshot

    try:
        raw = await asyncio.wait_for(rate_cache.get(CACHE_KEY), CACHE_TIMEOUT_SECONDS)
        if raw is None:
            return None
        if len(raw) > 4096:
            return None
        data = json.loads(raw)
        if data["base"] != "USD" or data["quote"] != "NGN" or not isinstance(data["rate"], str):
            return None
        row = SimpleNamespace(base="USD", quote="NGN", rate=Decimal(data["rate"]),
                              fetched_at=datetime.fromisoformat(data["fetched_at"]),
                              source_updated_at=datetime.fromisoformat(data["source_updated_at"]))
        if not row.rate.is_finite() or not Decimal("0") < row.rate < Decimal("10000000000"):
            return None
        info = snapshot(row, datetime.now(timezone.utc), max_age_hours)
        return info if info["available"] else None
    except (RedisError, asyncio.TimeoutError):
        logger.warning("Rate cache read unavailable; using database")
    except (ValueError, TypeError, KeyError, ArithmeticError, OverflowError):
        logger.warning("Invalid cached rate; using database")
    return None


async def cache_rate(info):
    if not info["available"]:
        return
    remaining = int((datetime.fromisoformat(info["expires_at"]) - datetime.now(timezone.utc)).total_seconds())
    ttl = min(CACHE_TTL_SECONDS, remaining)
    if ttl <= 0:
        return
    try:
        await asyncio.wait_for(rate_cache.set(CACHE_KEY, json.dumps(info), ex=ttl), CACHE_TIMEOUT_SECONDS)
    except (RedisError, asyncio.TimeoutError):
        logger.warning("Rate cache write unavailable; database rate retained")
