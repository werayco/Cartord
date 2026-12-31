from typing import Literal
from uuid import UUID

from langchain_core.messages import AIMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END
from langgraph.types import Command, interrupt

from app.core.config import settings
from app.core.utils import guard_interrupt_reply
from app.services.agent_state import AgentState
from app.services.agent_tools import call_service
from app.services.money_display import display_rate, converted_amount


def _finish(message: str) -> Command[Literal["__end__"]]:
    return Command(goto=END, update={
        "messages": [AIMessage(content=message)],
        "order_detail_id": None,
        "intent": "general",
    })


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


async def order_detail_node(state: AgentState) -> Command[Literal["__end__"]]:
    candidate = state.get("order_detail_id")
    question = "What is the full order ID? You can copy it from My orders."
    while True:
        if candidate:
            if str(candidate).strip().lower() in {"cancel", "stop", "never mind", "nevermind"}:
                return _finish("Order lookup cancelled.")
            try:
                order_id = str(UUID(str(candidate).strip()))
                break
            except ValueError:
                question = "That isn't a full order ID. Copy the full ID from My orders, or say cancel."
        candidate = interrupt({"question": question})
        stopped = await guard_interrupt_reply(candidate, question, kind="order_id")
        if stopped:
            return stopped

    writer = get_stream_writer()
    writer({"type": "thought", "message": "Looking up your order details..."})
    try:
        result = await call_service(
            "GET",
            f"{settings.ORDER_BASE_URL.rstrip('/')}/api/v1/order/{order_id}",
            str(state["user_id"]),
            "orders:read",
        )
    except TimeoutError:
        return _finish("Order lookup timed out. Please try again shortly.")

    if result.get("error"):
        if result.get("status") == 404:
            return _finish("I couldn't find that order in your account. Please check the order ID.")
        return _finish("I couldn't retrieve your order details. Please try again shortly.")

    currency, rate = await display_rate(str(state["user_id"]), call_service)

    def display(value):
        amount = converted_amount(value, rate, 4 if currency == "USD" else 2)
        return f"{currency} {amount}" if amount is not None else "Unavailable"

    lines = [
        f"Order **{order_id}**",
        f"Status: {_cell(result.get('status') or 'Unavailable')}",
    ]
    if result.get("created_at"):
        lines.append(f"Created: {_cell(result['created_at'])}")
    items = result.get("order_items") or []
    if items:
        lines.extend(["", "| Item | Quantity | Line total |", "| --- | ---: | ---: |"])
        for item in items:
            lines.append(
                f"| {_cell(item.get('item_name') or item.get('sku') or 'Unavailable')} "
                f"| {_cell(item.get('item_quantity', 'Unavailable'))} "
                f"| {display(item.get('item_amount'))} |"
            )
    else:
        lines.extend(["", "Item details are unavailable for this order."])
    lines.extend(["", f"Total: {display(result.get('total_amount'))}"])
    return _finish("\n\n".join(lines[:2]) + "\n" + "\n".join(lines[2:]))
