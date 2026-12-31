import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from tests import test_order_detail_flow  # Environment and mocked slot models.
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command
from app.services.agent_state import AgentState
from app.core.utils import route_tool_result
from app.services import agent_tools as tools
from app.nodes import customer_agent, intent_classifier
from app.core.schemas import IntentClassification


class TransactionToolsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        preference = patch("app.services.money_display.preferred_currency", new=AsyncMock(return_value="NGN"))
        preference.start()
        self.addCleanup(preference.stop)

    async def test_payment_amount_is_rendered_without_model_relabelling(self):
        details = {"payment_id": str(uuid4()), "order_id": str(uuid4()),
                   "amount": "0.01", "currency": "USD", "status": "SUCCESS"}
        with patch.object(customer_agent, "get_chat_model") as model:
            result = await customer_agent.Agent({"messages": [ToolMessage(
                content=json.dumps(details), name="get_payment_status", tool_call_id="payment",
            )]}, {})
        model.assert_not_called()
        self.assertIn("USD 0.01", result["messages"][0].content)

    async def test_usd_product_search_tool_delegates_currency_conversion(self):
        from decimal import Decimal
        with patch.object(tools, "get_stream_writer", return_value=lambda _: None), patch.object(
            tools, "search_price_range", new=AsyncMock(return_value={"products": [], "currency": "USD"})
        ) as search:
            result = await tools.search_products_by_price.coroutine(max_price=Decimal("35.89"), user_id="user", currency="USD")
        search.assert_awaited_once_with(Decimal("35.89"), Decimal("0"), "USD", None, "user", tools.call_service)
        self.assertEqual(result["currency"], "USD")

    async def test_reference_reply_keeps_payment_or_transfer_context(self):
        for intent in ("payment_detail", "transfer_detail"):
            with self.subTest(intent=intent), patch.object(intent_classifier, "get_chat_model") as model:
                result = await intent_classifier.classify_intent({
                    "intent": intent,
                    "messages": [HumanMessage(content="check the status"),
                                 AIMessage(content="Please share the reference number."),
                                 HumanMessage(content=str(uuid4()))],
                }, {})
                self.assertEqual(result.goto, "general_agent")
                model.assert_not_called()

    async def test_classifier_receives_recent_conversation_for_followups(self):
        messages = [HumanMessage(content="I made a transfer and want to check its status"),
                    AIMessage(content="Please share the transfer reference."),
                    HumanMessage(content=f"Here it is: {uuid4()}")]
        with patch.object(intent_classifier, "get_chat_model"), patch.object(
            intent_classifier, "ainvoke_with_metrics",
            new=AsyncMock(return_value=IntentClassification(intent="transfer_detail")),
        ) as classify:
            result = await intent_classifier.classify_intent({"messages": messages}, {})
        self.assertEqual(result.goto, "general_agent")
        self.assertEqual(classify.call_args.args[1][1:], messages)

    async def test_lookup_dispatches_without_model_then_allows_summary(self):
        for intent, name in (("payment_detail", "get_payment_status"),
                             ("transfer_detail", "get_transfer_status")):
            model = MagicMock()
            model.bind_tools.return_value.ainvoke = AsyncMock(return_value=AIMessage(content="Done"))
            with self.subTest(intent=intent), patch.object(customer_agent, "get_chat_model", return_value=model):
                state = {"intent": intent, "messages": [HumanMessage(content="check status")]}
                response = await customer_agent.Agent(state, {})
                self.assertEqual(response["messages"][0].tool_calls[0]["name"], name)
                self.assertEqual(response["messages"][0].tool_calls[0]["args"], {"query": "check status"})
                identifier = str(uuid4())
                state["messages"].append(HumanMessage(content=f"Here it is: {identifier.upper()}"))
                response = await customer_agent.Agent(state, {})
                self.assertEqual(response["messages"][0].tool_calls[0]["args"], {"query": f"Here it is: {identifier.upper()}"})
                model.assert_not_called()
                state["messages"].append(ToolMessage(content='{"status":"completed"}', tool_call_id="lookup"))
                await customer_agent.Agent(state, {})
                self.assertEqual(model.bind_tools.call_args.kwargs, {})

    async def test_multiple_references_ask_for_clarification_without_lookup(self):
        for tool in (tools.get_payment_status, tools.get_transfer_status):
            identifier = str(uuid4())
            graph, state, config = self.status_graph(tool, {"query": f"Check {identifier} and {uuid4()}"})
            with patch.object(tools, "call_service", new=AsyncMock(return_value={"status": "completed"})) as call:
                result = await graph.ainvoke(state, config)
                self.assertIn("Which", result["__interrupt__"][0].value["question"])
                call.assert_not_awaited()
                await graph.ainvoke(Command(resume=identifier), config)
                call.assert_awaited_once()
                self.assertTrue(call.call_args.args[1].endswith(identifier))

    async def test_transfer_history_does_not_start_status_interrupt(self):
        model = MagicMock()
        model.bind_tools.return_value.ainvoke = AsyncMock(return_value=AIMessage(content="History"))
        with patch.object(customer_agent, "get_chat_model", return_value=model):
            await customer_agent.Agent({"intent": "transfer_history", "messages": [
                HumanMessage(content="Show my last five transfers")
            ]}, {})
        model.bind_tools.assert_called_once_with(tools.CUSTOMER_TOOLS)

    async def test_direct_lookup_interrupt_resumes_through_tool_node(self):
        from langgraph.prebuilt import tools_condition
        from app.nodes.tool_node import tool_node

        for intent, kind in (("payment_detail", "payment"), ("transfer_detail", "transfer")):
            builder = StateGraph(AgentState)
            builder.add_node("general_agent", customer_agent.Agent)
            builder.add_node("tools", tool_node)
            builder.add_edge(START, "general_agent")
            builder.add_conditional_edges("general_agent", tools_condition, {"tools": "tools", END: END})
            graph = builder.compile(checkpointer=MemorySaver())
            config = {"configurable": {"thread_id": str(uuid4())}}
            model = MagicMock()
            model.bind_tools.return_value.ainvoke = AsyncMock(return_value=AIMessage(content="Completed"))
            with self.subTest(intent=intent), patch.object(customer_agent, "get_chat_model", return_value=model), patch.object(
                tools, "call_service", new=AsyncMock(return_value={"status": "completed"})
            ) as call:
                result = await graph.ainvoke({"intent": intent, "user_id": "user", "messages": [
                    HumanMessage(content="Check the status")
                ]}, config)
                self.assertTrue(result["__interrupt__"])
                model.assert_not_called()
                call.assert_not_awaited()
                identifier = str(uuid4())
                result = await graph.ainvoke(Command(resume=identifier), config)
                call.assert_awaited_once()
                self.assertTrue(call.call_args.args[1].endswith(f"/{kind}s/{identifier}"))
                self.assertEqual(result["messages"][-1].content, "Completed")
                model.bind_tools.assert_called_once_with(tools.CUSTOMER_TOOLS)

    def status_graph(self, tool, args):
        builder = StateGraph(AgentState)
        builder.add_node("tools", ToolNode([tool]))
        builder.add_edge(START, "tools")
        builder.add_edge("tools", END)
        graph = builder.compile(checkpointer=MemorySaver())
        state = {"user_id": "user", "messages": [AIMessage(content="", tool_calls=[
            {"name": tool.name, "args": args, "id": "lookup"}
        ])]}
        return graph, state, {"configurable": {"thread_id": str(uuid4())}}

    async def test_missing_id_interrupts_retries_invalid_reply_and_resumes(self):
        for tool, kind in ((tools.get_payment_status, "payment"),
                           (tools.get_transfer_status, "transfer")):
            for args in ({}, {"query": "Check the status"}):
                with self.subTest(tool=tool.name, args=args), patch.object(
                    tools, "call_service", new=AsyncMock(return_value={"status": "completed"})
                ) as call, patch("app.core.utils.is_interrupt_reply_related", new=AsyncMock(return_value=True)):
                    graph, state, config = self.status_graph(tool, args)
                    result = await graph.ainvoke(state, config)
                    self.assertIn(kind, result["__interrupt__"][0].value["question"])
                    call.assert_not_awaited()
                    result = await graph.ainvoke(Command(resume="../invalid"), config)
                    self.assertIn("isn't a valid", result["__interrupt__"][0].value["question"])
                    call.assert_not_awaited()
                    identifier = str(uuid4())
                    result = await graph.ainvoke(Command(resume=f"Here is my reference: {identifier.upper()}"), config)
                    call.assert_awaited_once()
                    self.assertTrue(call.call_args.args[1].endswith(f"/{kind}s/{identifier}"))
                    self.assertEqual(call.call_args.args[2:], ("user", "wallet:read"))
                    self.assertEqual(json.loads(result["messages"][-1].content)["status"], "completed")

    async def test_cancel_and_topic_change_end_lookup_without_request(self):
        for tool in (tools.get_payment_status, tools.get_transfer_status):
            for reply in ("cancel", "show me shoes"):
                with self.subTest(tool=tool.name, reply=reply), patch.object(
                    tools, "call_service", new=AsyncMock()
                ) as call, patch("app.core.utils.is_interrupt_reply_related", new=AsyncMock(return_value=False)):
                    graph, state, config = self.status_graph(tool, {})
                    await graph.ainvoke(state, config)
                    result = await graph.ainvoke(Command(resume=reply), config)
                    call.assert_not_awaited()
                    message = result["messages"][-1]
                    self.assertTrue(json.loads(message.content)["interrupt_flow_ended"])
                    routed = route_tool_result({"messages": [message]})
                    self.assertEqual(routed.goto, END)

    async def test_payment_and_transfer_use_distinct_endpoints(self):
        identifier = uuid4()
        for base in ("http://payment:9005", "http://payment:9005/api/v1/"):
            for tool, suffix in ((tools.get_payment_status, "payments"),
                                 (tools.get_transfer_status, "transfers")):
                with self.subTest(base=base, tool=tool.name), patch.object(tools.settings, "PAYMENT_BASE_URL", base), patch.object(
                    tools, "call_service", new=AsyncMock(return_value={"status": "completed"})
                ) as call:
                    result = await tool.ainvoke({"query": f"Check the status of {str(identifier).upper()}", "user_id": "user"})
                    call.assert_awaited_once_with("GET", f"http://payment:9005/api/v1/wallets/{suffix}/{identifier}", "user", "wallet:read")
                    self.assertEqual(result["status"], "completed")

    async def test_history_pagination_and_invalid_limits(self):
        with patch.object(tools, "call_service", new=AsyncMock(return_value={"transfers": []})) as call:
            await tools.get_transfer_history.ainvoke({"user_id": "user", "limit": 5, "offset": 10})
            self.assertEqual(call.call_args.kwargs["params"], {"limit": 5, "offset": 10})
            call.reset_mock()
            result = await tools.get_transfer_history.ainvoke({"user_id": "user", "limit": 101})
            self.assertTrue(result["error"])
            call.assert_not_awaited()

    async def test_lookup_errors_are_preserved(self):
        for status in (404, 503):
            error = {"error": True, "status": status, "message": "Unavailable"}
            with patch.object(tools, "call_service", new=AsyncMock(return_value=error)):
                result = await tools.get_payment_status.ainvoke({"user_id": "user", "query": str(uuid4())})
                self.assertEqual(result, error)

    async def test_lookup_intents_route_to_tool_agent(self):
        for intent in ("payment_detail", "transfer_detail"):
            with patch.object(intent_classifier, "get_chat_model"), patch.object(
                intent_classifier, "ainvoke_with_metrics", new=AsyncMock(return_value=IntentClassification(intent=intent))
            ):
                result = await intent_classifier.classify_intent({"messages": [HumanMessage(content="check progress")]}, {})
                self.assertEqual(result.goto, "general_agent")

    def test_tools_registered_and_user_identity_hidden_from_model(self):
        for tool in (tools.get_payment_status, tools.get_transfer_status, tools.get_transfer_history):
            self.assertIn(tool, tools.CUSTOMER_TOOLS)
            self.assertNotIn("user_id", tool.tool_call_schema.model_json_schema()["properties"])
