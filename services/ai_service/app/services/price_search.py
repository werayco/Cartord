import asyncio
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, localcontext
from app.core.config import settings
from app.services.wallet_display import preferred_currency


async def search_price_range(max_price, min_price, currency, query, user_id, call_service):
    currency = currency or await preferred_currency(user_id, call_service)
    if currency not in ("NGN", "USD"):
        return {"error": "Price search supports NGN and USD."}
    if (not max_price.is_finite() or not min_price.is_finite()
            or min_price < 0 or max_price <= 0 or min_price > max_price or max_price > Decimal("1000000000000")):
        return {"error": "Enter a valid positive budget and a minimum no greater than the maximum."}
    rate = Decimal("1")
    if currency == "USD":
        try:
            info = await asyncio.wait_for(call_service("GET", f"{settings.PAYMENT_BASE_URL.rstrip('/')}/exchange-rates",
                                                       user_id, "wallet:read"), timeout=5)
            if info.get("error") or not info.get("available") or info.get("base") != "USD" or info.get("quote") != "NGN":
                return {"error": "USD exchange rate is unavailable. Please try again shortly."}
            if not isinstance(info.get("rate"), str):
                raise ValueError("Invalid rate")
            rate = Decimal(info["rate"])
            if (not rate.is_finite() or not Decimal("0") < rate < Decimal("10000000000")
                    or datetime.fromisoformat(info["expires_at"]) <= datetime.now(timezone.utc)):
                raise ValueError("Invalid or expired rate")
        except (asyncio.TimeoutError, ValueError, TypeError, KeyError, InvalidOperation):
            return {"error": "USD exchange rate is unavailable or expired. Please try again shortly."}
    with localcontext() as context:
        context.prec = 40
        lower = (min_price * rate).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
        upper = (max_price * rate).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
    if lower > upper:
        return {"products": [], "count": 0, "currency": currency}
    result = await call_service("GET", f"{settings.INVENTORY_BASE_URL}/api/v1/inventory/search/by-price",
                                user_id, "catalog:read", params={"max_price": str(upper), "min_price": str(lower), "query": query, "limit": 20})
    if result.get("error"):
        return {"error": result.get("message", "Product search unavailable.")}
    products = []
    for product in result.get("response") or []:
        price = Decimal(str(product["unit_price"]))
        products.append({**product, "currency": "NGN",
                         "display_price": str((price / rate).quantize(Decimal("0.0001" if currency == "USD" else "0.01"), rounding=ROUND_HALF_UP)),
                         "display_currency": currency})
    return {"products": products, "count": len(products), "currency": currency,
            "max_price": str(max_price), "min_price": str(min_price)}
