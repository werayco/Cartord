from typing import Literal
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.graph import END
from langgraph.types import Command, interrupt

from app.core.config import settings
from app.core.logging import logger
from app.core.schemas import OrderSlots
from app.core.utils import _image_url, _order_summary, _price, _product_choices
from app.core.utils import guard_interrupt_reply
from app.services.agent_state import AgentState
from app.services.agent_tools import call_service, fetch_item_details
from app.services.wallet_display import fetch_wallet_display, wallet_balance_message
from app.services.money_display import display_rate, converted_amount
from app.services.llm_factory import get_chat_model


CANCEL_WORDS = {"cancel", "never mind", "nevermind", "stop", "no thanks", "no"}

CONFIRM_WORDS = {"yes", "y", "confirm", "yeah", "yep", "sure", "go ahead", "do it"}


slot_llm = get_chat_model(
    "slot",
    temperature=0,
    max_tokens=512,
).with_structured_output(OrderSlots, method="json_mode")


async def collect_order_details(
    state: AgentState, config: RunnableConfig
) -> Command[Literal["validate_item", "collect_order_details", "__end__"]]:

    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "collect_order_details",
            "message": "Checking the product and quantity for your order...",
        }
    )

    draft = dict(state.get("order_draft") or {})

    missing = []

    if not draft.get("product_query") and not draft.get("sku"):
        missing.append("which product you'd like (name or description)")

    if not draft.get("quantity"):
        missing.append("how many you'd like")

    if not missing:
        return Command(goto="validate_item")

    writer(
        {
            "type": "thought",
            "node": "collect_order_details",
            "message": "I need a few more details to continue.",
        }
    )

    answer = interrupt(
        {"question": f"Sure, could you tell me {' and '.join(missing)}?"}
    )

    stopped = await guard_interrupt_reply(answer, "; ".join(missing), config)
    if stopped:
        return stopped

    if isinstance(answer, str) and answer.strip().lower() in CANCEL_WORDS:
        return Command(
            goto=END,
            update={
                "order_draft": {},
                "messages": [AIMessage(content="No problem, I've cancelled that.")],
            },
        )

    text = str(answer).strip()

    if text.isdecimal():
        draft["quantity"] = int(text)

    else:
        slots: OrderSlots = await slot_llm.ainvoke(
            [
                SystemMessage(
                    content=(
                        "Extract order details as JSON. "
                        "Return product_query, quantity, and explicitly stated currency (NGN or USD). "
                        "Use null for missing values."
                    )
                ),
                HumanMessage(content=text),
            ],
            config,
        )

        if slots.product_query:
            draft["product_query"] = slots.product_query

        if slots.quantity:
            draft["quantity"] = slots.quantity
        if slots.currency:
            draft["currency"] = slots.currency

    return Command(goto="collect_order_details", update={"order_draft": draft})


async def validate_item(
    state: AgentState,
) -> Command[
    Literal["validate_item", "check_wallet", "collect_order_details", "__end__"]
]:

    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "validate_item",
            "message": "Checking your product selection...",
        }
    )

    draft = dict(state.get("order_draft") or {})

    query = draft.get("product_query")

    if "search_matches" in draft:
        result = {"response": draft["search_matches"]}

    else:
        writer(
            {
                "type": "thought",
                "node": "validate_item",
                "message": "Searching the catalog for matching products...",
            }
        )

        result = await fetch_item_details(query, state["user_id"])

        if not result.get("error") and len(result.get("response") or []) > 1:
            draft["search_matches"] = result["response"]

            return Command(goto="validate_item", update={"order_draft": draft})

    if result.get("error"):
        return Command(
            goto=END,
            update={
                "messages": [
                    AIMessage(
                        content="I couldn't search the catalog right now. Please try again in a moment."
                    )
                ]
            },
        )

    items = result.get("response") or []

    if not items:
        return Command(
            goto="collect_order_details",
            update={
                "order_draft": {"quantity": draft.get("quantity")},
                "messages": [
                    AIMessage(
                        content=f'I couldn\'t find a match for "{query}".'
                        "Could you describe the product or try another name?"
                    )
                ],
            },
        )

    if len(items) > 1:
        writer(
            {
                "type": "thought",
                "node": "validate_item",
                "message": "Several products match. Please choose one from the options.",
            }
        )

        answer = interrupt(
            {
                "question": "I found several products. Which one would you like? Reply with its number, or cancel.",
                "card": _product_choices(items),
            }
        )

        stopped = await guard_interrupt_reply(answer,
            "Choose a product by its number, or cancel. Options: " + str([item["name"] for item in items]), kind="choice")
        if stopped:
            return stopped

        if isinstance(answer, str) and answer.strip().lower() in CANCEL_WORDS:
            return Command(
                goto=END,
                update={
                    "order_draft": {},
                    "messages": [
                        AIMessage(
                            content="No problem, I've cancelled that. What would you like to do next?"
                        )
                    ],
                },
            )

        choice = str(answer).strip()

        if not choice.isdecimal() or not 1 <= int(choice) <= len(items):
            return Command(
                goto="collect_order_details",
                update={
                    "order_draft": {"quantity": draft.get("quantity")},
                    "messages": [
                        AIMessage(
                            content="I couldn't identify that selection. Please describe the product you'd like."
                        )
                    ],
                },
            )

        item = items[int(choice) - 1]

    else:
        item = items[0]

    draft.pop("search_matches", None)

    draft["sku"] = item["sku"]

    draft["product_name"] = item["name"]

    draft["price"] = str(_price(item["unit_price"]))

    draft["quantity"] = int(draft["quantity"])

    draft["image_url"] = _image_url(item)

    return Command(goto="check_wallet", update={"order_draft": draft})


async def check_wallet(
    state: AgentState,
) -> Command[Literal["confirm_order", "__end__"]]:

    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "check_wallet",
            "message": "Checking whether your wallet can cover this order...",
        }
    )

    draft = dict(state.get("order_draft") or {})

    price = _price(draft["price"])

    quantity = int(draft["quantity"])

    total = price * quantity

    url = f"{settings.PAYMENT_BASE_URL}/wallets/buyer"

    wallet = await call_service("GET", url, state["user_id"], "wallet:read")

    if wallet.get("error"):
        return Command(
            goto=END,
            update={
                "messages": [
                    AIMessage(
                        content="I couldn't check your wallet balance right now, so I've paused the order."
                    )
                ]
            },
        )

    balance = _price(wallet["current_balance"])

    draft["price"] = str(price)

    draft["quantity"] = quantity

    if balance < total:
        return Command(
            goto=END,
            update={
                "order_draft": {},
                "messages": [
                    AIMessage(
                        content=f"This order comes to {total:.2f}, but your wallet balance is only "
                        f"{balance:.2f}. That's not enough to cover it."
                    )
                ],
            },
        )

    return Command(
        goto="confirm_order", update={"order_draft": {**draft, "total": str(total)}}
    )


async def confirm_order(
    state: AgentState,
) -> Command[Literal["place_order", "__end__"]]:

    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "confirm_order",
            "message": "Your order summary is ready for confirmation.",
        }
    )

    draft = dict(state.get("order_draft") or {})

    currency, rate = await display_rate(state["user_id"], call_service, draft.get("currency"))
    places = 4 if currency == "USD" else 2
    card = {**_order_summary(draft), "display_currency": currency,
            "display_unit_price": converted_amount(draft["price"], rate, places),
            "display_total": converted_amount(draft["total"], rate, places)}
    answer = interrupt(
        {
            "question": "Should I place this order? Your wallet will be charged in NGN; other currencies are display estimates.",
            "cards": [
                card,
                {"kind": "yes_no", "yes": "Yes", "no": "No"},
            ],
        }
    )

    stopped = await guard_interrupt_reply(answer, "Confirm whether to place this order: yes or no", kind="confirmation")
    if stopped:
        return stopped

    if isinstance(answer, str) and answer.strip().lower() in CONFIRM_WORDS:
        return Command(goto="place_order")

    if str(answer).strip().lower() not in CANCEL_WORDS:
        return Command(goto="confirm_order", update={"messages": [AIMessage(content="Please reply yes to place the order, or no to cancel.")]})

    return Command(
        goto=END,
        update={
            "order_draft": {},
            "messages": [AIMessage(content="Okay, I won't place that order.")],
        },
    )


async def place_order_node(state: AgentState) -> Command[Literal["__end__"]]:

    logger.info("place_order_node: starting order submission")

    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "place_order_node",
            "message": "Submitting your order...",
        }
    )

    draft = dict(state.get("order_draft") or {})

    logger.info(
        "place_order_node: order draft prepared sku=%s quantity=%s has_delivery_address=%s",
        draft.get("sku"),
        draft.get("quantity"),
        bool(draft.get("delivery_address_id")),
    )

    idempotency_key = str(uuid4())

    url = f"{settings.ORDER_BASE_URL}/api/v1/order/place/{idempotency_key}"
    payload = [{"sku": draft["sku"], "quantity": draft["quantity"]}]
    if draft.get("delivery_address_id"):
        payload[0]["delivery_address_id"] = draft["delivery_address_id"]
    logger.info(
        "place_order_node: calling order service url=%s user_id=%s payload=%s",
        url,
        state.get("user_id"),
        payload,
    )
    try:
        result = await call_service(
            "POST", url, state["user_id"], "orders:write", json=payload
        )

        logger.info(
            "place_order_node: order service response type=%s has_error=%s",
            type(result).__name__,
            isinstance(result, dict) and bool(result.get("error")),
        )

    except Exception:
        logger.exception("place_order_node: order service call failed")
        raise

    if isinstance(result, list) and result and isinstance(result[0], dict):
        result = result[0]

    if not isinstance(result, dict):
        logger.error(
            "place_order_node: unexpected order service response type=%s value=%r",
            type(result).__name__,
            result,
        )

        result = {"error": "Unexpected order service response"}
    if result.get("error"):
        message = "I couldn't place the order — please try again in a moment."

    else:
        message = f"Done! I've placed your order for {draft['quantity']} x {draft.get('product_name', draft['sku'])}."
        if result.get("order_id"):
            message += f"\n\nOrder ID: {result['order_id']}"
        if result.get("payment_id"):
            message += f"\nPayment ID: {result['payment_id']}\n\nPayment is processing. You'll receive an email with the result."

    return Command(
        goto=END, update={"order_draft": {}, "messages": [AIMessage(content=message)]}
    )


async def wallet_balance_node(state: AgentState) -> Command[Literal["__end__"]]:
    writer = get_stream_writer()

    writer(
        {
            "type": "thought",
            "node": "wallet_balance_node",
            "message": "Retrieving your wallet balance...",
        }
    )

    writer(
        {
            "type": "thought",
            "node": "wallet_balance_node",
            "message": "Hold on a sec...",
        }
    )

    wallet = await fetch_wallet_display(state["user_id"], call_service)

    if wallet.get("error"):
        writer(
            {
                "type": "thought",
                "node": "wallet_balance_node",
                "message": "Oops! Something is going on...",
            }
        )

        message = "I couldn't check your wallet balance right now."

    else:
        message = wallet_balance_message(wallet)

    return Command(goto=END, update={"messages": [AIMessage(content=message)]})
