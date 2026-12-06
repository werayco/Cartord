from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_groq import ChatGroq

from app.core.config import settings
from app.services.agent_state import AgentState
from app.services.agent_tools import CUSTOMER_TOOLS

llm = ChatGroq(
    model="openai/gpt-oss-safeguard-20b",
    api_key=settings.LLM_API_KEY,
    temperature=settings.TEMPERATURE,
    streaming=True,
    max_tokens=512,
)

llm_customer = llm.bind_tools(CUSTOMER_TOOLS)

CUSTOMER_SYSTEM_PROMPT = (
    "You are Cartord's shopping assistant. Help the customer manage their existing "
    "orders and answer questions using the tools available to you. Never invent order, "
    "product, or account data you have not fetched with a tool. Placing new orders is "
    "handled by a separate flow, not by you. "
    "Never mention or discuss administrators, admin accounts, admin dashboards, or "
    "internal platform administration in your responses. "
    "When you present several rows, such as prices, write them as a Markdown table "
    "and keep the surrounding text as normal sentences. Do not use HTML."
)


async def Agent(state: AgentState, config: RunnableConfig) -> AgentState:
    messages = [SystemMessage(content=CUSTOMER_SYSTEM_PROMPT), *state["messages"]]

    response = await llm_customer.ainvoke(messages, config)
    return {"messages": [response]}
