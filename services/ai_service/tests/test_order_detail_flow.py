"""Run: python -m unittest tests.test_order_detail_flow (no network required)."""
import os
from decimal import Decimal
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

for key, value in {
    "AI_DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
    "REDIS_HOST": "localhost", "REDIS_PORT": "6379",
    "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092", "JWT_PRIVATE_KEY": "test",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4317",
    "AUTH_DELEGATION_SECRET": "test", "PAYMENT_BASE_URL": "http://payment:9005",
    "USE_LOCAL_EMBEDDING_MODEL": "False", "GEMINI_API_KEY": "test-not-a-real-key",
}.items():
    os.environ.setdefault(key, value)

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from app.core.schemas import IntentClassification
from app.nodes import intent_classifier, order_detail_flow
from app.services import agent_tools

# Other flows construct slot models at import time; no real model is needed here.
with patch("app.services.llm_factory.get_chat_model", return_value=MagicMock()):
    from app.nodes import entry_point


class OrderDetailFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        rate = patch.object(order_detail_flow, "display_rate", new=AsyncMock(return_value=("NGN", Decimal("1"))))
        rate.start()
        self.addCleanup(rate.stop)
        relevance = patch("app.core.utils.is_interrupt_reply_related", new=AsyncMock(return_value=True))
        relevance.start(); self.addCleanup(relevance.stop)
        self.user_id = str(uuid4())
        self.order_id = str(uuid4())
        self.config = {"configurable": {"thread_id": str(uuid4())}}
        self.order = {"id": self.order_id, "status": "confirmed", "total_amount": 45,
                      "order_items": [
                          {"item_name": "Shirt", "item_quantity": 2, "item_amount": 30},
                          {"item_name": "Shoes", "item_quantity": 1, "item_amount": 15},
                      ]}
        with patch.object(entry_point, "get_checkpointer", new=AsyncMock(return_value=MemorySaver())):
            self.graph = await entry_point.node_registry()
        self.factory = patch.object(intent_classifier, "get_chat_model", return_value=MagicMock())
        self.factory.start()
        self.addCleanup(self.factory.stop)

    async def start(self, order_id=None):
        classification = IntentClassification(intent="order_detail", order_id=order_id)
        with patch.object(intent_classifier, "ainvoke_with_metrics", new=AsyncMock(return_value=classification)):
            return await self.graph.ainvoke({
                "messages": [HumanMessage(content=f"Show my order {order_id or ''}")],
                "user_id": self.user_id,
            }, self.config)

    async def test_order_details_convert_line_and_total_to_usd(self):
        self.order["total_amount"] = "8.04"
        self.order["order_items"] = [{"item_name": "Coffee", "item_quantity": 1, "item_amount": "8.04"}]
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(return_value=self.order)), patch.object(
            order_detail_flow, "display_rate", new=AsyncMock(return_value=("USD", Decimal("1393.1858"))),
        ):
            result = await self.start(self.order_id)
        reply = result["messages"][-1].content
        self.assertEqual(reply.count("USD 0.0058"), 2)
        self.assertNotIn("8.04", reply)

    async def test_classifier_routes_to_node_and_returns_all_items(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(return_value=self.order)) as request:
            result = await self.start(self.order_id.upper())
        request.assert_awaited_once_with(
            "GET", f"{order_detail_flow.settings.ORDER_BASE_URL.rstrip('/')}/api/v1/order/{self.order_id}",
            self.user_id, "orders:read",
        )
        reply = result["messages"][-1].content
        for expected in (self.order_id, "confirmed", "Shirt", "Shoes", "30.00", "45.00"):
            self.assertIn(expected, reply)
        self.assertIsNone(result["order_detail_id"])
        self.assertEqual(result["intent"], "general")

    async def test_missing_and_invalid_id_interrupt_then_resume(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(return_value=self.order)) as request:
            result = await self.start()
            self.assertTrue(result["__interrupt__"])
            request.assert_not_awaited()
            result = await self.graph.ainvoke(Command(resume="../summary"), self.config)
            self.assertTrue(result["__interrupt__"])
            request.assert_not_awaited()
            result = await self.graph.ainvoke(Command(resume=self.order_id), self.config)
        request.assert_awaited_once()
        self.assertIn(self.order_id, result["messages"][-1].content)

    async def test_cancel_exits_without_request(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock()) as request:
            await self.start()
            result = await self.graph.ainvoke(Command(resume="cancel"), self.config)
        request.assert_not_awaited()
        self.assertEqual(result["messages"][-1].content, "Order lookup cancelled.")

    async def test_other_users_or_missing_order_does_not_leak_details(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(return_value={"error": True, "status": 404})):
            result = await self.start(self.order_id)
        self.assertIn("couldn't find that order in your account", result["messages"][-1].content)
        self.assertNotIn("Shirt", result["messages"][-1].content)

    async def test_unavailable_service_returns_error(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(return_value={"error": True, "status": 503})):
            result = await self.start(self.order_id)
        self.assertIn("try again shortly", result["messages"][-1].content)

    async def test_timeout_returns_error(self):
        with patch.object(order_detail_flow, "call_service", new=AsyncMock(side_effect=TimeoutError)):
            result = await self.start(self.order_id)
        self.assertIn("timed out", result["messages"][-1].content)

    def test_detail_lookup_is_not_a_customer_tool(self):
        self.assertNotIn("get_order_details", [tool.name for tool in agent_tools.CUSTOMER_TOOLS])
        self.assertIn("order_detail", self.graph.get_graph().nodes)
