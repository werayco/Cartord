from datetime import timedelta

from typing import Annotated

from uuid import UUID


import aiohttp

from aiobreaker import CircuitBreaker, CircuitBreakerError

from langchain_core.tools import tool

from langgraph.config import get_stream_writer

from langgraph.prebuilt import InjectedState

from langgraph.types import interrupt


from app.core.config import settings

from app.core.logging import logger

from app.db.session import AsyncSessionLocal

from app.services.rag_pipeline import RAGPipeline

from app.services.memory_service import (
    delete_memory as delete_user_memory,
    save_memory as save_user_memory,
    search_memories,
)

from app.services.token_provider import TokenDelegationError, get_token, invalidate


breaker = CircuitBreaker(fail_max=5, timeout_duration=timedelta(seconds=30))


async def call_service(
    method: str,
    url: str,
    user_id: str,
    scope: str,
    json: dict | None = None,
    params: dict | None = None,
) -> dict:

    params = {key: value for key, value in (params or {}).items() if value is not None}

    for attempt in (1, 2):
        try:
            token = await get_token(user_id, scope)

        except TokenDelegationError as e:
            logger.error(f"{method} {url} not sent - token delegation failed: {e}")

            return {
                "error": True,
                "status": 503,
                "message": "Service temporarily unavailable, please try again shortly.",
            }

        headers = {"Authorization": f"Bearer {token}"}

        async def _do_request():

            async with (
                aiohttp.ClientSession() as session,
                session.request(
                    method, url, json=json, params=params, headers=headers
                ) as response,
            ):
                response.raise_for_status()

                return await response.json()

        try:
            return await breaker.call_async(_do_request)

        except CircuitBreakerError:
            logger.error(f"{method} {url} short-circuited - breaker open")

            return {
                "error": True,
                "status": 503,
                "message": "Service temporarily unavailable, please try again shortly.",
            }

        except aiohttp.ClientResponseError as e:
            if e.status == 401 and attempt == 1:
                invalidate(user_id, scope)

                continue

            logger.error(f"{method} {url} failed: {e.status} - {e.message}")

            return {"error": True, "status": e.status, "message": e.message}

        except aiohttp.ClientError as e:
            logger.error(f"{method} {url} connection error: {e}")

            return {"error": True, "status": 503, "message": "Service unavailable"}


async def fetch_item_details(query: str, user_id: str) -> dict:
    """Search the catalog by product name; return ranked matches with their SKUs."""

    url = f"{settings.SEARCH_BASE_URL}/api/v1/search/items"

    return await call_service(
        "GET", url, user_id, "catalog:read", params={"query": query}
    )


@tool
async def search_products_by_price(
    max_price: float,
    user_id: Annotated[str, InjectedState("user_id")],
    min_price: float = 0,
    query: str | None = None,
) -> dict:
    """Find currently in-stock products in Nigerian naira within a price range.

    Use this for requests such as “show me products under ₦50,000”. Pass
    max_price=50000 and leave min_price at zero. Prices are numeric naira;
    do not pass a currency symbol or commas.
    """
    writer = get_stream_writer()
    writer({"type": "thought", "message": "Looking for products in that price range..."})
    result = await call_service(
        "GET",
        f"{settings.INVENTORY_BASE_URL}/api/v1/inventory/search/by-price",
        user_id,
        "catalog:read",
        params={
            "max_price": max_price,
            "min_price": min_price,
            "query": query,
            "limit": 20,
        },
    )
    if result.get("error"):
        return {"error": result.get("message", "Product search unavailable.")}
    products = result.get("response") or []
    return {
        "products": products,
        "count": len(products),
        "max_price": max_price,
        "min_price": min_price,
    }


@tool
async def change_delivery_address(
    user_id: Annotated[str, InjectedState("user_id")],
    shipping_address: str | None = None,
) -> dict:
    """Update the signed-in customer's default shipping address on their account.

    Pass shipping_address only if the customer already stated the new address in

    their message. Leave it unset if they only said they want to change it without

    giving the new address, you'll be prompted and can retry with the value."""

    if not shipping_address:
        answer = interrupt(
            {"question": "Sure, what would you like your new shipping address to be?"}
        )

        shipping_address = str(answer)

    writer = get_stream_writer()

    writer({"type": "thought", "message": "Updating your shipping address..."})

    url = f"{settings.AUTH_BASE_URL}/api/v1/auth/buyer/update"

    result = await call_service(
        "PATCH",
        url,
        user_id,
        "profile:write",
        json={"shipping_address": shipping_address},
    )

    if result.get("error"):
        writer(
            {"type": "thought", "message": "I couldn't update your shipping address."}
        )

        return {"error": result.get("message", "Shipping address update failed.")}

    writer(
        {
            "type": "card",
            "card": {
                "kind": "shipping_address",
                "shipping_address": shipping_address,
            },
        }
    )

    writer({"type": "thought", "message": "Your shipping address has been updated."})

    return "Shipping address updated."


@tool
async def get_order_summary(user_id: Annotated[str, InjectedState("user_id")]) -> dict:
    """Get the signed-in customer's own order summary and analytics, including total orders, delivered orders, total spend, active orders, failed or cancelled orders, and most-ordered products."""

    writer = get_stream_writer()

    writer({"type": "thought", "message": "Analyzing your order history..."})

    url = f"{settings.ORDER_BASE_URL}/api/v1/order/summary"

    result = await call_service("GET", url, user_id, "orders:read")

    if result.get("error"):
        writer(
            {"type": "thought", "message": "I couldn't retrieve your order analytics."}
        )

        return {"error": result.get("message", "Order summary unavailable.")}

    orders = []

    for raw in (result.get("orders") or [])[:12]:
        orders.append(
            {
                "sku": raw.get("sku") or "",
                "quantity": int(raw.get("quantity") or 0),
                "unit_price": float(raw.get("unit_price") or 0),
                "status": raw.get("status") or "",
                "created_at": raw.get("created_at") or "",
            }
        )

    writer(
        {
            "type": "card",
            "card": {
                "kind": "order_history",
                "total_orders": int(result.get("total_orders") or 0),
                "delivered_orders": int(result.get("delivered_orders") or 0),
                "total_spend": float(result.get("total_spend") or 0),
                "orders": orders,
            },
        }
    )

    writer({"type": "thought", "message": "Your order analytics are ready."})

    total_orders = int(result.get("total_orders") or 0)

    delivered_orders = int(result.get("delivered_orders") or 0)

    total_spend = float(result.get("total_spend") or 0)

    return (
        f"Totals: {total_orders} orders, {delivered_orders} delivered, "
        f"spend {total_spend:.2f}."
    )


@tool
async def get_wallet_balance(user_id: Annotated[str, InjectedState("user_id")]) -> dict:
    """Get the signed-in customer's current wallet balance."""

    writer = get_stream_writer()

    writer({"type": "thought", "message": "Checking your wallet balance..."})

    url = f"{settings.PAYMENT_BASE_URL}/wallets/buyer"

    writer({"type": "thought", "message": "Hold on a sec..."})

    writer({"type": "thought", "message": "Working on it..."})

    result = await call_service("GET", url, user_id, "wallet:read")

    if result.get("error"):
        return {"error": result.get("message", "Wallet balance unavailable.")}

    return f"Current_balance of the user is {result['current_balance']}"


@tool
async def get_faq_response(question: str) -> dict:
    """Answer a general store/product FAQ question about Cartord using the store's knowledge base."""

    writer = get_stream_writer()

    writer(
        {"type": "thought", "message": "Looking that up in the store knowledge base..."}
    )

    async with AsyncSessionLocal() as db:
        documents = await RAGPipeline.retrieve_documents(question, db)

        result = {"document_text": [doc.content for doc in documents]}

    writer({"type": "thought", "message": "I found the relevant information."})

    return result


@tool
async def remember_user_preference(
    content: str,
    user_id: Annotated[UUID, InjectedState("user_id")],
) -> str:
    """Save a user fact or preference only when the user explicitly asks you to remember it."""

    content = content.strip()

    if not content:
        return "I need something specific to remember."

    writer = get_stream_writer()

    writer({"type": "thought", "message": "Saving that to your personal memory..."})

    async with AsyncSessionLocal() as db:
        memory = await save_user_memory(user_id, content, db)

    writer({"type": "thought", "message": "Your memory has been saved."})

    return f"I'll remember that: {memory.content}"


@tool
async def search_user_memory(
    query: str,
    user_id: Annotated[UUID, InjectedState("user_id")],
) -> str:
    """Search only the signed-in user's saved personal memories for relevant context."""

    writer = get_stream_writer()

    writer({"type": "thought", "message": "Checking your saved memories..."})

    async with AsyncSessionLocal() as db:
        memories = await search_memories(user_id, query, db)

    if not memories:
        return "No matching personal memories were found."

    return "\n".join(f"- {memory.content}" for memory in memories)


@tool
async def forget_user_memory(
    query: str,
    user_id: Annotated[UUID, InjectedState("user_id")],
) -> str:
    """Delete the closest matching saved personal memory for the signed-in user."""

    async with AsyncSessionLocal() as db:
        deleted = await delete_user_memory(user_id, query, db)

    return (
        "That memory has been forgotten." if deleted else "I couldn't find that memory."
    )


CUSTOMER_TOOLS = [
    search_products_by_price,
    change_delivery_address,
    get_order_summary,
    get_wallet_balance,
    get_faq_response,
    remember_user_preference,
    search_user_memory,
    forget_user_memory,
]


tools = CUSTOMER_TOOLS
