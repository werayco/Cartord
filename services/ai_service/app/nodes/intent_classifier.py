from typing import Literal
from time import perf_counter


from langchain_core.messages import HumanMessage, SystemMessage

from langchain_core.runnables import RunnableConfig

from langchain_groq import ChatGroq

from langgraph.types import Command


from app.core.config import settings
from app.core.logging import logger

from app.core.schemas import IntentClassification

from app.services.agent_state import AgentState
from app.services.llm_observability import ainvoke_with_metrics


classifier_llm = ChatGroq(
    model="openai/gpt-oss-safeguard-20b",
    api_key=settings.LLM_API_KEY,
    temperature=0,
    max_tokens=256,
).with_structured_output(IntentClassification)


INTENT_SYSTEM_PROMPT = (
    "Classify the customer's latest message into exactly one intent: "
    "'place_order' if they want to buy a new item, 'check_balance' if they're asking "
    "about their wallet balance, 'transfer_money' if they want to send money to another user, otherwise 'general'. "
    "Extract recipient_name and amount from the latest message when explicitly stated. "
    "For example, if the latest message is 'I want to send it to [NAME]', return "
    "intent='transfer_money', recipient_name='[NAME]', and amount=null. "
    "Do not infer an amount from earlier messages when the latest message does not state one. "
    "Only fill in product_query, quantity, recipient_name, or amount when explicitly stated."
)


async def classify_intent(
    state: AgentState, config: RunnableConfig
) -> Command[
    Literal["collect_order_details", "wallet_balance", "rencie_flow", "general_agent"]
]:
    # A one-word reply to a transfer prompt (for example, "olamide") has no
    # standalone intent. Keep it inside the pending transfer flow until both
    # recipient and amount have been collected.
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

    messages = [
        SystemMessage(content=INTENT_SYSTEM_PROMPT),
        latest_user_message,
    ]

    started_at = perf_counter()
    logger.info("Intent classifier started")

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

    if result.intent == "place_order":
        draft = dict(state.get("order_draft") or {})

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

        if result.recipient_name:
            draft["recipient_query"] = result.recipient_name

        if result.amount is not None:
            draft["amount"] = result.amount

        return Command(
            goto="rencie_flow",
            update={"intent": result.intent, "transfer_draft": draft},
        )

    return Command(goto="general_agent", update={"intent": result.intent})
