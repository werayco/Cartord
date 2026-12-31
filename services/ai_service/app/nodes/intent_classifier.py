from typing import Literal
from time import perf_counter
from uuid import UUID


from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from langchain_core.runnables import RunnableConfig

from langgraph.types import Command

from app.core.logging import logger
from app.core.schemas import IntentClassification
from app.services.agent_state import AgentState
from app.services.llm_factory import get_chat_model
from app.services.llm_observability import ainvoke_with_metrics
from app.services.wallet_display import preferred_currency
from app.services.agent_tools import call_service


INTENT_SYSTEM_PROMPT = (
    "Extract currency as NGN or USD and currency_explicit=true only when stated in the latest message. "
    "When currency is omitted, set currency_explicit=false; code will retrieve the user's preference. "
    "Extract amounts as exact decimal strings, including fractional amounts like '0.50'. Never round them. "
    "Classify the customer's latest message into exactly one intent: "
    "'place_order' if they want to buy a new item, 'check_balance' if they're asking "
    "about their wallet balance, 'transfer_money' if they want to send money to another user, 'order_detail' if they ask about a specific existing order's details, status, or items, otherwise 'general'. "
    "General order history or aggregate order analytics are 'general'. An order lookup is never 'place_order'. "
    "Use 'policy_question' for Cartord facts, creator, ownership, history, policies, and return/refund/exchange guidance, "
    "including 'How do I return an item?' and 'I want to return my order'. "
    "Use 'order_detail' only for explicit order lookups, not policy guidance. "
    "Use 'payment_detail' for purchase payment status/details, including messages mentioning a payment ID. "
    "Use 'transfer_detail' for the status/details of a specific existing money transfer. "
    "Use 'transfer_history' to list past transfers; this does not require a reference number. "
    "These intents route to lookup tools. A payment ID is not an order ID. "
    "Use recent conversation context to identify what a follow-up reference refers to. "
    "A UUID alone does not identify an order; never infer order_detail merely from its format. "
    "If its purpose is unclear, use general so the assistant can clarify. "
    "Checking an existing transfer is never 'transfer_money'; that intent starts a NEW transfer. "
    "For order_detail, extract order_id only if the user supplied the full order UUID; otherwise return null. "
    "Extract recipient_name and amount from the latest message when explicitly stated. "
    "For example, if the latest message is 'I want to send it to [NAME]', return "
    "intent='transfer_money', recipient_name='[NAME]', and amount=null. "
    "Do not infer an amount from earlier messages when the latest message does not state one. "
    "Only fill in product_query, quantity, recipient_name, amount, or order_id when explicitly stated."
)


async def classify_intent(
    state: AgentState, config: RunnableConfig
) -> Command[
    Literal["collect_order_details", "wallet_balance", "rencie_flow", "order_detail", "general_agent"]
]:
    transfer_draft = state.get("transfer_draft") or {}
    if state.get("intent") == "transfer_money" and transfer_draft and not (
        transfer_draft.get("recipient") and transfer_draft.get("amount")
    ):
        return Command(goto="rencie_flow")

    latest_user_message = next(
        message
        for message in reversed(state["messages"])
        if isinstance(message, HumanMessage)
    )

    try:
        UUID(str(latest_user_message.content).strip())
    except ValueError:
        pass
    else:
        if state.get("intent") in {"payment_detail", "transfer_detail"}:
            return Command(goto="general_agent")

    conversation = [
        message for message in state["messages"]
        if isinstance(message, HumanMessage)
        or (isinstance(message, AIMessage) and not message.tool_calls and message.content)
    ][-8:]
    messages = [SystemMessage(content=INTENT_SYSTEM_PROMPT), *conversation]

    started_at = perf_counter()
    logger.info("Intent classifier started")

    classifier_llm = get_chat_model(
        "classifier", temperature=0, max_tokens=256,
        api_key=config.get("configurable", {}).get("user_llm_api_key")
    ).with_structured_output(IntentClassification)
    result: IntentClassification = await ainvoke_with_metrics(
        classifier_llm, messages, "classifier", config
    )

    logger.info(
        "Intent classifier finished intent=%s recipient=%s amount=%s duration_ms=%.0f",
        result.intent,
        result.recipient_name,
        result.amount,
        (perf_counter() - started_at) * 1000,
    )
    if result.intent == "order_detail":
        return Command(
            goto="order_detail",
            update={"intent": result.intent, "order_detail_id": result.order_id},
        )

    if result.intent == "place_order":
        draft = dict(state.get("order_draft") or {})
        draft["currency"] = result.currency if result.currency_explicit else await preferred_currency(state["user_id"], call_service)

        if result.product_query:
            draft["product_query"] = result.product_query

        if result.quantity:
            draft["quantity"] = result.quantity

        return Command(
            goto="collect_order_details",
            update={"intent": result.intent, "order_draft": draft},
        )

    if result.intent == "check_balance":
        return Command(goto="wallet_balance", update={"intent": result.intent})

    if result.intent == "transfer_money":
        draft = dict(state.get("transfer_draft") or {})
        draft["currency"] = result.currency if result.currency_explicit else await preferred_currency(state["user_id"], call_service)

        if result.recipient_name:
            draft["recipient_query"] = result.recipient_name

        if result.amount is not None:
            draft["amount"] = str(result.amount)

        return Command(
            goto="rencie_flow",
            update={"intent": result.intent, "transfer_draft": draft},
        )

    return Command(goto="general_agent", update={"intent": result.intent})
