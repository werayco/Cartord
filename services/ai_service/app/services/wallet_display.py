import asyncio
import logging
from decimal import Decimal, InvalidOperation
from uuid import UUID
from redis.exceptions import RedisError
from app.core.config import settings
from app.db.redis_client import redis_client
from app.core.logging import logger

CURRENCY_TTL_SECONDS = 300

async def preferred_currency(user_id, call_service):
    key = f"cartord:user:display-currency:v1:{UUID(str(user_id))}"
    try:
        currency = await asyncio.wait_for(redis_client.get(key), timeout=0.25)
        if currency in ("NGN", "USD"):
            return currency
    except (RedisError, asyncio.TimeoutError):
        logger.warning("Currency cache unavailable; reading preferences")
    try:
        preferences = await asyncio.wait_for(call_service(
            "GET", f"{settings.AUTH_BASE_URL.rstrip('/')}/api/v1/auth/buyer/preferences",
            user_id, "users:read"), timeout=5)
    except asyncio.TimeoutError:
        return "NGN"
    if preferences.get("error"):
        return "NGN"
    currency = "USD" if preferences.get("currency") == "USD" else "NGN"
    try:
        await asyncio.wait_for(redis_client.set(key, currency, ex=CURRENCY_TTL_SECONDS), timeout=0.25)
    except (RedisError, asyncio.TimeoutError):
        logger.warning("Currency cache write unavailable")
    return currency


async def fetch_wallet_display(user_id, call_service):
    currency = await preferred_currency(user_id, call_service)
    wallet = await call_service("GET", f"{settings.PAYMENT_BASE_URL.rstrip('/')}/wallets/buyer",
                                user_id, "wallet:read", params={"display_currency": currency})
    if wallet.get("error"):
        return {"error": "Wallet balance unavailable."}
    display = wallet.get("display")
    if display is None:
        display = {"amount": wallet.get("current_balance"), "currency": "NGN"}
    try:
        amount = Decimal(str(display["amount"]))
        if not amount.is_finite() or display["currency"] not in ("NGN", "USD"):
            raise ValueError("Invalid wallet display")
        return {"amount": format(amount, ".4f" if display["currency"] == "USD" else ".2f"), "currency": display["currency"]}
    except (KeyError, TypeError, InvalidOperation, ValueError):
        return {"error": "Wallet balance unavailable."}


def wallet_balance_message(display):
    if display.get("error"):
        return "I couldn't check your wallet balance right now."
    places = 4 if display["currency"] == "USD" else 2
    return f"Your wallet balance is {display['currency']} {Decimal(display['amount']):,.{places}f}."
