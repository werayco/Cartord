import ast
import asyncio
from contextlib import aclosing
from concurrent.futures import ThreadPoolExecutor
import threading
from contextvars import ContextVar
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import AsyncMock, Mock

from langchain_core.messages import AIMessage, HumanMessage
from app.core.serialization import serialize_event


class ConsumerStreamTests(unittest.IsolatedAsyncioTestCase):
    async def run_stream(self, event, cancelled=False):
        source = ast.parse(Path("app/kafka/consumer.py").read_text())
        cls = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == "KafkaConsumer")
        method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "handle_message_created")
        redis = SimpleNamespace(set=AsyncMock(return_value=True), get=AsyncMock(return_value=cancelled), publish=AsyncMock())
        scope = dict(aclosing=aclosing, time=time, logger=Mock(), redis_client=redis, serialize_event=serialize_event,
                     IDEMPOTENCY_TTL_SECONDS=3600, CANCEL_CHECK_INTERVAL_SECONDS=0.35,
                     conversation_channel=lambda value: value, get_user_groq_key=AsyncMock(return_value=None),
                     get_model_name=lambda value: ("test", "test"), StreamMetrics=Mock(),
                     HumanMessage=HumanMessage, AIMessage=AIMessage, _mapping=lambda value: value,
                     extract_usage=lambda value: {"output_tokens": 0})
        exec(compile(ast.Module(body=[method], type_ignores=[]), "consumer_handler", "exec"), scope)
        marker = ContextVar("stream_marker", default=None)
        closed = []
        async def stream(*args, **kwargs):
            token = marker.set("active")
            try:
                yield event
            finally:
                marker.reset(token)
                closed.append(asyncio.current_task())
        consumer = SimpleNamespace(
            _get_graph=AsyncMock(return_value=SimpleNamespace(aget_state=AsyncMock(return_value=SimpleNamespace(next=False)), astream=stream)),
            persist_reply=AsyncMock(return_value="reply"), _schedule_title_generation=Mock())
        try:
            await scope["handle_message_created"](consumer, {"message_id": "message", "conversation_id": "conversation", "content": "order status", "is_new_conversation": False})
        finally:
            self.assertEqual(closed, [asyncio.current_task()])
            self.assertIsNone(marker.get())
        return [json.loads(call.args[1]) for call in redis.publish.await_args_list]

    async def test_decimal_order_event_reaches_publisher(self):
        events = await self.run_stream(("custom", {"type": "card", "card": {"total": Decimal("45.0100")}}))
        self.assertEqual(events[0]["card"]["total"], "45.0100")
        self.assertEqual(events[-1]["type"], "done")

    async def test_cancel_closes_in_same_context(self):
        self.assertEqual(await self.run_stream(("custom", {}), cancelled=True), [])

    async def test_serialization_failure_closes_in_same_context(self):
        with self.assertRaises(TypeError):
            await self.run_stream(("custom", {"unsupported": object()}))

    async def test_interrupt_closes_in_same_context(self):
        events = await self.run_stream(("updates", {"__interrupt__": [SimpleNamespace(value={"question": "Choose an order", "cards": [{"total": Decimal("1.20")}]})]}))
        self.assertEqual(events[0]["cards"][0]["total"], "1.20")
        self.assertEqual(events[0]["type"], "question")


class ConsumerThreadTests(unittest.IsolatedAsyncioTestCase):
    async def test_poll_and_close_share_context(self):
        source = ast.parse(Path("app/kafka/consumer.py").read_text())
        cls = next(node for node in source.body if isinstance(node, ast.ClassDef) and node.name == "KafkaConsumer")
        method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "consume")
        scope = dict(asyncio=asyncio, ThreadPoolExecutor=ThreadPoolExecutor, logger=Mock())
        exec(compile(ast.Module(body=[method], type_ignores=[]), "consume", "exec"), scope)
        marker = ContextVar("kafka_marker", default=None)
        token = None
        threads = []
        def poll(timeout):
            nonlocal token
            if token is not None:
                marker.reset(token)
            token = marker.set("polling")
            threads.append(threading.get_ident())
            if len(threads) == 2:
                consumer._running = False
            return None
        def close():
            marker.reset(token)
            threads.append(threading.get_ident())
        consumer = SimpleNamespace(consumer=SimpleNamespace(subscribe=Mock(), poll=poll, close=close), _on_assign=Mock(), _running=False)
        await scope["consume"](consumer)
        self.assertEqual(len(threads), 3)
        self.assertEqual(len(set(threads)), 1)
        self.assertNotEqual(threads[0], threading.get_ident())
