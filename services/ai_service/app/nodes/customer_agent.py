from time import perf_counter
import json
from uuid import uuid4
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from app.core.config import settings
from app.core.logging import logger
from app.services.agent_state import AgentState
from app.services.agent_tools import CUSTOMER_TOOLS
from app.services.llm_factory import get_chat_model
from app.services.transfer_display import transfer_status_text
from app.services.money_display import payment_status_text


CUSTOMER_SYSTEM_PROMPT = (
    "For product budget searches, use search_products_by_price, which supports NGN and USD. "
    "Pass the currency explicitly stated by the customer, or omit it to use their saved preference. "
    "Do not refuse USD searches or manually convert budgets. Show returned display_price and display_currency; "
    "unit_price is the original NGN price. If a rate is unavailable, report the tool's error. "
    "You are Cartord's shopping assistant. Help the customer manage their existing "
    "orders and answer only Cartord-related questions using your tools. Never fabricate facts, "
    "people, ownership, policies, links, or account data. If tools do not establish an answer, say you do not know. Placing new orders is "
    "handled by a separate flow, not by you. "
    "Use get_faq_response for Cartord facts, creator, history, and policy questions; do not ask for an order ID. "
    "Use only retrieved policy; if unavailable, say so. You cannot initiate returns, refunds, "
    "or exchanges; explain that limitation and give only documented next steps. "
    "Use get_payment_status for purchase payments, get_transfer_status for an existing money transfer, "
    "and get_transfer_history for transfers the user has sent. Never treat payment or transfer IDs as order IDs. "
    "Pass the user's original message as query to the matching status tool, even if no reference is supplied; "
    "the tool will pause to ask the user for it. Ask for clarification if the lookup type or ID is ambiguous; "
    "never invent an ID or status. "
    "A lookup returning not found is not evidence of failure or success: a newly allocated payment "
    "may not have been processed yet. Report service errors honestly. "
    "Be warm and concise. Briefly acknowledge greetings; redirect unrelated questions to Cartord. "
    "When the user explicitly asks you to remember something, use the personal memory "
    "tool. When answering a question that may depend on something previously saved, "
    "search the user's personal memory before saying you do not know. Never claim to "
    "remember something unless the memory tool returned it. "
    "Refer to payment and transfer IDs as reference numbers in customer-facing replies. "
    "Show transfer recipient names, creation times, and amounts. Never display recipient IDs, "
    "even from earlier conversation messages. If a name is unavailable, say unavailable. "
    "Do not call them UUIDs or add '(the UUID)' or '(UUID)'. "
    "Never mention or discuss administrators, admin accounts, admin dashboards, or "
    "internal platform administration in your responses. "
    "When you present several rows, such as prices, write them as a Markdown table "
    "and keep the surrounding text as normal sentences. Do not use HTML."
)


async def Agent(state: AgentState, config: RunnableConfig) -> AgentState:
    lookup = {
        "payment_detail": "get_payment_status",
        "transfer_detail": "get_transfer_status",
    }.get(state.get("intent"))
    latest = state["messages"][-1]
    if state.get("intent") == "policy_question" and isinstance(latest, HumanMessage):
        return {"messages": [AIMessage(content="", tool_calls=[{
            "name": "get_faq_response",
            "args": {"question": str(latest.content)},
            "id": f"policy_{uuid4().hex}",
        }])]}
    if isinstance(latest, ToolMessage) and latest.name in {"get_transfer_status", "get_payment_status"}:
        try:
            details = json.loads(latest.content)
        except (ValueError, TypeError):
            details = None
        if (latest.name == "get_payment_status" and isinstance(details, dict)
                and not details.get("error") and details.get("payment_id")
                and details.get("currency") in {"NGN", "USD"}):
            return {"messages": [AIMessage(content=payment_status_text(details))]}
        if isinstance(details, dict) and not details.get("error") and details.get("id"):
            return {"messages": [AIMessage(content=transfer_status_text(details))]}
    if lookup and isinstance(latest, HumanMessage):
        return {"messages": [AIMessage(content="", tool_calls=[{
            "name": lookup,
            "args": {"query": str(latest.content)},
            "id": f"lookup_{uuid4().hex}",
        }])]}

    messages = [SystemMessage(content=CUSTOMER_SYSTEM_PROMPT), *state["messages"]]
    started_at = perf_counter()
    logger.info("Customer agent LLM started message_count=%s", len(messages))

    llm_customer = get_chat_model(
        "customer", temperature=settings.TEMPERATURE, streaming=True,
        max_tokens=512, api_key=config.get("configurable", {}).get("user_llm_api_key")
    ).bind_tools(CUSTOMER_TOOLS)

    response = await llm_customer.ainvoke(messages, config)

    logger.info(
        "Customer agent LLM finished duration_ms=%.0f",
        (perf_counter() - started_at) * 1000,
    )
    return {"messages": [response]}
