import asyncio
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from app.core.config import settings
from app.services.wallet_display import preferred_currency


async def display_rate(user_id, call_service, currency=None):
    currency = currency or await preferred_currency(user_id, call_service)
    if currency == "USD":
        try:
            base = settings.PAYMENT_BASE_URL.rstrip("/")
            if not base.endswith("/api/v1"):
                base += "/api/v1"
            info = await asyncio.wait_for(call_service(
                "GET", f"{base}/exchange-rates",
                user_id, "wallet:read"), timeout=5)
            if (info.get("error") or not info.get("available")
                    or info.get("base") != "USD" or info.get("quote") != "NGN"
                    or not isinstance(info.get("rate"), str)):
                raise ValueError("Unavailable rate")
            rate = Decimal(info["rate"])
            if (not rate.is_finite() or not Decimal("0") < rate < Decimal("10000000000")
                    or datetime.fromisoformat(info["expires_at"]) <= datetime.now(timezone.utc)):
                raise ValueError("Invalid or expired rate")
            return "USD", rate
        except (TimeoutError, ValueError, TypeError, KeyError, InvalidOperation):
            pass
    return "NGN", Decimal("1")


def converted_amount(value, rate, places=4):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            return None
        with localcontext() as context:
            context.prec = 40
            return format((amount / rate).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), f".{places}f")
    except (InvalidOperation, ValueError, TypeError):
        return None


async def payment_display(result, user_id, call_service):
    if result.get("error"):
        return result
    currency, rate = await display_rate(user_id, call_service)
    return {**result, "amount": converted_amount(result.get("amount"), rate, 4 if currency == "USD" else 2), "currency": currency}


def payment_status_text(details):
    amount = details.get("amount")
    label = f"{details['currency']} {amount}" if amount is not None else "Unavailable"
    return (f"Payment reference: {details['payment_id']}\n\n"
            f"Status: {details.get('status', 'Unavailable')}\n\n"
            f"Amount: {label}\n\n"
            f"Order: {details.get('order_id', 'Unavailable')}")
