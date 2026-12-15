from time import perf_counter

from langchain_core.messages import SystemMessage

from langchain_core.runnables import RunnableConfig


from app.core.config import settings
from app.core.logging import logger

from app.services.agent_state import AgentState

from app.services.agent_tools import CUSTOMER_TOOLS
from app.services.llm_factory import get_chat_model


CUSTOMER_SYSTEM_PROMPT = (
    "You are Cartord's shopping assistant. Help the customer manage their existing "
    "orders and answer questions using the tools available to you. Never invent order, "
    "product, or account data you have not fetched with a tool. Placing new orders is "
    "handled by a separate flow, not by you. "
    "You may respond naturally to brief greetings, small talk, acknowledgements, and "
    "messages that change the subject. Be warm and concise; do not refuse simply "
    "because the message is not about shopping or orders. "
    "When the user explicitly asks you to remember something, use the personal memory "
    "tool. When answering a question that may depend on something previously saved, "
    "search the user's personal memory before saying you do not know. Never claim to "
    "remember something unless the memory tool returned it. "
    "Never mention or discuss administrators, admin accounts, admin dashboards, or "
    "internal platform administration in your responses. "
    "When you present several rows, such as prices, write them as a Markdown table "
    "and keep the surrounding text as normal sentences. Do not use HTML."
)


async def Agent(state: AgentState, config: RunnableConfig) -> AgentState:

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
