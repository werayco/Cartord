import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from tests import test_order_detail_flow  # Environment and mocked slot-model setup.
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from app.core import utils
from app.core.schemas import InterruptReplyRelevance
from app.nodes import order_flow, order_detail_flow, rencie_flow, tool_node
from app.services import agent_tools
from app.services.agent_state import AgentState


class RelevanceClassifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_classifies_semantic_reply_with_user_model_config(self):
        config = {"configurable": {"user_llm_api_key": "test-key"}}
        with patch("app.services.llm_factory.get_chat_model", return_value=MagicMock()) as model, patch(
            "app.services.llm_observability.ainvoke_with_metrics",
            new=AsyncMock(return_value=InterruptReplyRelevance(related=False)),
        ) as invoke:
            result = await utils.guard_interrupt_reply("show me shoes", "Enter the transfer OTP", config, kind="otp")
        self.assertEqual(result.goto, END)
        model.assert_called_once_with("classifier", temperature=0, max_tokens=128, api_key="test-key")
        self.assertEqual(invoke.call_args.args[2], "interrupt_relevance")

    async def test_clear_structured_inputs_do_not_require_llm(self):
        with patch("app.services.llm_factory.get_chat_model") as model:
            for reply, kind in (("the otp is 012345", "otp"), ("12345", "otp"),
                                ("-2", "number"), ("99", "choice"),
                                (str(uuid4()), "order_id"), ("yes", "confirmation"),
                                ("cancel", "text"), ("resend", "otp")):
                with self.subTest(reply=reply):
                    self.assertIsNone(await utils.guard_interrupt_reply(reply, "test", kind=kind))
        model.assert_not_called()

    async def test_otp_digits_are_not_sent_to_relevance_model(self):
        with patch("app.services.llm_factory.get_chat_model", return_value=MagicMock()), patch(
            "app.services.llm_observability.ainvoke_with_metrics",
            new=AsyncMock(return_value=InterruptReplyRelevance(related=True)),
        ) as invoke:
            self.assertIsNone(await utils.guard_interrupt_reply("I received 12345, is it too short?", "OTP", {}, kind="otp"))
        payload = invoke.call_args.args[1][1].content
        self.assertNotIn("12345", payload)
        self.assertIn("#####", payload)

    async def test_classifier_failure_ends_without_accepting_reply(self):
        with patch.object(utils, "is_interrupt_reply_related", new=AsyncMock(side_effect=TimeoutError)):
            result = await utils.guard_interrupt_reply("anything", "recipient")
        self.assertEqual(result.goto, END)
        self.assertEqual(result.update["transfer_draft"], {})
        self.assertEqual(result.update["order_draft"], {})
        self.assertIsNone(result.update["order_detail_id"])
        self.assertIn("couldn't check", result.update["messages"][0].content)


class InterruptRoutingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = {"user_id": str(uuid4()), "messages": [HumanMessage(content="start")],
            "conversation_id": str(uuid4()), "intent": "transfer_money",
            "transfer_draft": {"transfer_id": str(uuid4()), "amount": "10",
                "recipient": {"id": str(uuid4()), "full_name": "Test", "email_masked": "t***"}},
            "order_draft": {"sku": "A", "quantity": 1, "price": 10, "total": 10}}
        for module in (rencie_flow, order_flow, order_detail_flow, agent_tools):
            p = patch.object(module, "get_stream_writer", return_value=MagicMock())
            p.start(); self.addCleanup(p.stop)

    async def test_all_six_node_interrupts_end_on_unrelated_reply(self):
        scenarios = [
            (rencie_flow, "collect_transfer_details", {"transfer_draft": {}}, True),
            (rencie_flow, "confirm_transfer", {}, False),
            (order_flow, "collect_order_details", {"order_draft": {}}, True),
            (order_flow, "validate_item", {"order_draft": {"quantity": 1, "search_matches": [
                {"name": "A", "unit_price": 10}, {"name": "B", "unit_price": 20}]}}, False),
            (order_flow, "confirm_order", {}, False),
            (order_detail_flow, "order_detail_node", {}, False),
        ]
        for module, name, changes, config in scenarios:
            with self.subTest(node=name), patch.object(module, "interrupt", return_value="tell me a joke"), patch.object(
                utils, "is_interrupt_reply_related", new=AsyncMock(return_value=False)
            ), patch.object(module, "call_service", new=AsyncMock()) as service:
                state = {**self.state, **changes}
                result = await getattr(module, name)(state, {}) if config else await getattr(module, name)(state)
                self.assertEqual(result.goto, END)
                self.assertEqual(result.update["intent"], "general")
                self.assertEqual(result.update["order_draft"], {})
                self.assertEqual(result.update["transfer_draft"], {})
                service.assert_not_awaited()

    async def test_related_invalid_otp_reprompts_without_payment_call(self):
        with patch.object(rencie_flow, "interrupt", return_value="12345"), patch.object(
            agent_tools, "call_service", new=AsyncMock()
        ) as service:
            result = await rencie_flow.confirm_transfer(self.state)
        self.assertEqual(result.goto, "confirm_transfer")
        service.assert_not_awaited()

    async def test_resumed_transfer_reaches_end_and_clears_checkpoint(self):
        graph = StateGraph(AgentState)
        graph.add_node("confirm_transfer", rencie_flow.confirm_transfer)
        graph.add_edge(START, "confirm_transfer")
        graph = graph.compile(checkpointer=MemorySaver())
        config = {"configurable": {"thread_id": str(uuid4())}}
        started = await graph.ainvoke(self.state, config)
        self.assertTrue(started["__interrupt__"])
        with patch.object(utils, "is_interrupt_reply_related", new=AsyncMock(return_value=False)), patch.object(
            agent_tools, "call_service", new=AsyncMock()
        ) as service:
            result = await graph.ainvoke(Command(resume="show me shoes"), config)
        self.assertEqual(result["transfer_draft"], {})
        self.assertEqual((await graph.aget_state(config)).next, ())
        service.assert_not_awaited()

    async def test_address_tool_interrupt_ends_without_general_agent_or_update(self):
        general = AsyncMock(return_value={})
        graph = StateGraph(AgentState)
        graph.add_node("tools", tool_node.tool_node)
        graph.add_node("general_agent", general)
        graph.add_edge(START, "tools")
        graph.add_edge("general_agent", END)
        graph = graph.compile(checkpointer=MemorySaver())
        config = {"configurable": {"thread_id": str(uuid4())}}
        state = {**self.state, "messages": [AIMessage(content="", tool_calls=[{
            "name": "change_delivery_address", "args": {}, "id": "address-call", "type": "tool_call",
        }])]}
        started = await graph.ainvoke(state, config)
        self.assertTrue(started["__interrupt__"])
        with patch.object(utils, "is_interrupt_reply_related", new=AsyncMock(return_value=False)), patch.object(
            agent_tools, "call_service", new=AsyncMock()
        ) as service:
            result = await graph.ainvoke(Command(resume="what is my wallet balance"), config)
        service.assert_not_awaited()
        general.assert_not_awaited()
        self.assertEqual((await graph.aget_state(config)).next, ())
        self.assertIsInstance(result["messages"][-1], AIMessage)

    def test_normal_tool_results_continue_to_general_agent(self):
        result = {"messages": [ToolMessage(content="done", tool_call_id="x", name="get_wallet_balance")]}
        self.assertEqual(utils.route_tool_result(result).goto, "general_agent")
