import asyncio
import importlib
import sys
from types import ModuleType
from unittest.mock import AsyncMock, patch

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.core.schemas import IntentClassification


def test_policy_routes_to_faq_then_answers_from_tool(question_text="How do I return an item?"):
    # Avoid loading the embedding model: retrieval is executed by the tool node.
    tools = ModuleType("app.services.agent_tools")
    tools.CUSTOMER_TOOLS = []
    with patch.dict(sys.modules, {"app.services.agent_tools": tools}):
        agent = importlib.import_module("app.nodes.customer_agent")
    classifier = importlib.import_module("app.nodes.intent_classifier")
    question = HumanMessage(content=question_text)
    model = AsyncMock()
    model.with_structured_output = lambda schema: model
    prediction = IntentClassification(intent="policy_question")
    with patch.object(classifier, "get_chat_model", return_value=model), patch.object(
        classifier, "ainvoke_with_metrics", new=AsyncMock(return_value=prediction)
    ):
        route = asyncio.run(classifier.classify_intent({"messages": [question]}, {}))
    assert route.goto == "general_agent"
    assert route.update["intent"] == "policy_question"

    state = {"messages": [question], **route.update}
    with patch.object(agent, "get_chat_model") as llm:
        result = asyncio.run(agent.Agent(state, {}))
        llm.assert_not_called()
    call = result["messages"][0].tool_calls[0]
    assert call["name"] == "get_faq_response"
    assert call["args"] == {"question": question.content}

    reply = AIMessage(content="Here are the steps from the return policy.")
    model = AsyncMock()
    model.bind_tools = lambda tools: model
    model.ainvoke.return_value = reply
    state["messages"] += result["messages"] + [ToolMessage(
        content='{"document_text": ["Contact the seller to request a return."]}',
        name="get_faq_response", tool_call_id=call["id"],
    )]
    with patch.object(agent, "get_chat_model", return_value=model):
        result = asyncio.run(agent.Agent(state, {}))
    assert result["messages"] == [reply]
    assert model.ainvoke.call_args.args[0][-1].name == "get_faq_response"


def test_status_lookup_still_uses_status_tool():
    tools = ModuleType("app.services.agent_tools")
    tools.CUSTOMER_TOOLS = []
    with patch.dict(sys.modules, {"app.services.agent_tools": tools}):
        agent = importlib.import_module("app.nodes.customer_agent")
    state = {"intent": "payment_detail", "messages": [HumanMessage(content="Check my payment")]}
    result = asyncio.run(agent.Agent(state, {}))
    assert result["messages"][0].tool_calls[0]["name"] == "get_payment_status"


def test_creator_questions_retrieve_knowledge():
    for question in ("Who owns Cartord?", "Who created Cartord?", "When did work on Cartord start?"):
        test_policy_routes_to_faq_then_answers_from_tool(question)


def test_creator_knowledge_contains_supplied_facts():
    from app.services.rag_internal_data import DATA
    for fact in ("Ray", "five years", "July 13, 2026", "https://github.com/werayco",
                 "https://www.linkedin.com/in/ayodeji-ray-a27547220"):
        assert fact in DATA
