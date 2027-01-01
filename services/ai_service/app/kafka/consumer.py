import asyncio
from contextlib import aclosing
from concurrent.futures import ThreadPoolExecutor

from app.core.serialization import serialize_event

import re
import time

from confluent_kafka import Consumer, Producer

from langchain_core.messages import AIMessage, HumanMessage

from langgraph.types import Command

from opentelemetry.instrumentation.confluent_kafka import ConfluentKafkaInstrumentor

from opentelemetry.trace import get_tracer_provider

from app.core.config import settings

from app.core.logging import logger

from app.core.utils import deserialize_from_json

from app.db.redis_client import redis_client

from app.db.session import AsyncSessionLocal

from app.models.message import Message

from app.nodes.entry_point import node_registry

from app.services.socket_registry import conversation_channel

from app.services.title_generator import generate_and_publish_title
from app.services.llm_factory import get_model_name
from app.services.user_llm_key import get_user_groq_key
from app.services.llm_observability import StreamMetrics, extract_usage


IDEMPOTENCY_TTL_SECONDS = 60 * 60
CANCEL_CHECK_INTERVAL_SECONDS = 0.35

_TOKEN_RE = re.compile(r'"access_token"\s*:\s*"[^"]*"')


_bg_tasks: set[asyncio.Task] = set()


def _mapping(value):

    if isinstance(value, dict):
        return value

    if isinstance(value, list):
        for item in reversed(value):
            if isinstance(item, dict):
                return item

    return {}


def _redact(value_bytes) -> str | None:

    if not value_bytes:
        return None

    return _TOKEN_RE.sub(
        '"access_token":"[REDACTED]"', value_bytes.decode(errors="replace")
    )


class KafkaConsumer:
    def __init__(self):
        inst = ConfluentKafkaInstrumentor()
        tracer_provider = get_tracer_provider()
        consumer = Consumer(
            {
                "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                "group.id": "ai-service",
                "auto.offset.reset": "latest",
                "enable.auto.commit": False,
            }
        )
        self.consumer = inst.instrument_consumer(
            consumer, tracer_provider=tracer_provider
        )

        dlq_producer = Producer({"bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS})
        self.dlq_producer = inst.instrument_producer(dlq_producer, tracer_provider)
        self._running = False
        self._graph = None

    @staticmethod
    def _on_assign(consumer, partitions):
        logger.info("Kafka partitions assigned: %s", partitions)
        consumer.assign(partitions)

    @staticmethod
    def _event_type(msg):
        headers = msg.headers()
        if not headers:
            return None

        for k, v in headers:
            if k == "eventType":
                return v.decode() if isinstance(v, bytes) else v
        return None

    async def consume(self):
        self.consumer.subscribe(
            ["chat", "payment"],
            on_assign=self._on_assign,
        )
        logger.info("Kafka consumer subscribed to topics: chat, payment")
        self._running = True

        loop = asyncio.get_event_loop()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-kafka")

        try:
            while self._running:
                # logger.debug("Polling Kafka for messages...")
                msg = await loop.run_in_executor(executor, self.consumer.poll, 0.1)
                if msg is None:
                    continue
                if msg.error():
                    logger.error(f"Kafka error: {msg.error()}")
                    continue

                logger.info(
                    "Kafka message received topic=%s partition=%s offset=%s event_type=%s",
                    msg.topic(),
                    msg.partition(),
                    msg.offset(),
                    self._event_type(msg),
                )

                event_type = self._event_type(msg)
                
                if event_type in {"transfer.completed", "transfer.failed"}:
                    try:
                        payload = deserialize_from_json(msg.value())
                        await self.handle_transfer_result(event_type, payload)
                    except Exception:
                        logger.exception("Failed to process transfer result")
                    finally:
                        await loop.run_in_executor(executor, self.consumer.commit, msg)
                    continue

                if event_type != "message.created":
                    logger.debug("Ignoring Kafka event_type=%s", event_type)
                    await loop.run_in_executor(executor, self.consumer.commit, msg)
                    continue

                key_bytes = msg.key()
                value_bytes = msg.value()

                try:
                    payload = deserialize_from_json(value_bytes)
                    await self.handle_message_created(payload)
                    await loop.run_in_executor(executor, self.consumer.commit, msg)

                except Exception as e:
                    logger.error(
                        f"Failed to process message at offset {msg.offset()}: {e}"
                    )

                    logger.error(
                        f"Message key: {key_bytes}, value: {_redact(value_bytes)}"
                    )

                    await loop.run_in_executor(
                        None, self._send_to_dlq, key_bytes, value_bytes, str(e)
                    )

                    await loop.run_in_executor(executor, self.consumer.commit, msg)

        finally:
            try:
                await loop.run_in_executor(executor, self.consumer.close)
            finally:
                executor.shutdown(wait=True)

    async def _get_graph(self):
        if self._graph is None:
            self._graph = await node_registry()
        return self._graph

    @staticmethod
    def _schedule_title_generation(conversation_id: str, content: str, api_key: str | None = None) -> None:
        logger.info(f"Generating title for new conversation {conversation_id}")

        task = asyncio.create_task(
            generate_and_publish_title(conversation_id, content, api_key)
        )

        _bg_tasks.add(task)
        task.add_done_callback(_bg_tasks.discard)

    async def handle_message_created(self, payload: dict) -> None:
        logger.info(f"Processing message.created event: {payload}")
        message_id = payload["message_id"]
        conversation_id = payload["conversation_id"]
        content = payload["content"]
        user_id = payload.get("user_id")
        logger.info(
            "Starting graph execution message_id=%s conversation_id=%s",
            message_id,
            conversation_id,
        )

        dedup_key = f"processed:{message_id}"
        logger.info(f"Checking deduplication key: {dedup_key}")
        was_new = await redis_client.set(
            dedup_key, "1", nx=True, ex=IDEMPOTENCY_TTL_SECONDS
        )
        if not was_new:
            logger.info(f"Message {message_id} already processed, skipping redelivery")
            return

        channel = conversation_channel(conversation_id)
        is_new_conversation = bool(payload.get("is_new_conversation"))
        logger.info(f"Fetching graph for conversation {conversation_id}")

        graph = await self._get_graph()
        logger.info("Graph ready conversation_id=%s", conversation_id)

        user_llm_api_key = await get_user_groq_key(user_id) if user_id else None
        config = {"configurable": {"thread_id": conversation_id, "user_llm_api_key": user_llm_api_key}}
        state = await graph.aget_state(config)
        logger.info("Graph state loaded conversation_id=%s has_next=%s", conversation_id, bool(state.next))
        if state.next:
            resume_input = Command(resume=content)

        else:
            resume_input = {
                "messages": [HumanMessage(content=content)],
                "user_id": user_id,
                "user_email": payload.get("user_email"),
                "conversation_id": conversation_id,
            }

        full_reply = ""
        provider, model = get_model_name("customer")
        stream_metrics = StreamMetrics(provider, model, "customer")
        output_chunks = 0
        output_tokens = 0
        last_cancel_check = 0.0

        try:
            async with aclosing(graph.astream(
                resume_input,
                stream_mode=["messages", "custom", "updates"],
                config=config,
            )) as stream:
                async for mode, data in stream:
                    now = time.monotonic()
                    if now - last_cancel_check >= CANCEL_CHECK_INTERVAL_SECONDS:
                        last_cancel_check = now
                        if await redis_client.get(f"cancelled:{message_id}"):
                            logger.info("Graph execution cancelled message_id=%s", message_id)
                            stream_metrics.finish(output_tokens or output_chunks)
                            return
                    logger.debug("Graph stream event message_id=%s mode=%s", message_id, mode)

                    if mode == "custom":
                        data = _mapping(data)

                        await redis_client.publish(
                            channel,
                            serialize_event(
                                {
                                    **data,
                                    "conversation_id": conversation_id,
                                    "message_id": message_id,
                                }
                            ),
                        )

                    elif mode == "messages":
                        message, metadata = data

                        if (
                            isinstance(message, AIMessage)
                            and metadata.get("langgraph_node") == "general_agent"
                            and isinstance(message.content, str)
                            and message.content
                        ):
                            full_reply += message.content
                            stream_metrics.observe_chunk()
                            output_chunks += 1
                            output_tokens = max(output_tokens, extract_usage(message)["output_tokens"])

                            await redis_client.publish(
                                channel,
                                serialize_event(
                                    {
                                        "type": "token",
                                        "conversation_id": conversation_id,
                                        "message_id": message_id,
                                        "delta": message.content,
                                    }
                                ),
                            )

                    elif mode == "updates":
                        data = _mapping(data)
                        if "__interrupt__" in data:
                            interrupt_obj = data["__interrupt__"][0]
                            value = interrupt_obj.value
                            question = (
                                value["question"] if isinstance(value, dict) else str(value)
                            )
                            payload = {
                                "type": "question",
                                "conversation_id": conversation_id,
                                "message_id": message_id,
                                "question": question,
                            }

                            if (
                                isinstance(value, dict)
                                and isinstance(value.get("cards"), list)
                                and value["cards"]
                            ):
                                payload["cards"] = value["cards"]
                            elif isinstance(value, dict) and value.get("card"):
                                payload["card"] = value["card"]

                            await redis_client.publish(channel, serialize_event(payload))
                            stream_metrics.finish(output_tokens or output_chunks)
                            if is_new_conversation:
                                self._schedule_title_generation(conversation_id, content, user_llm_api_key)
                            return

                        for node_name, node_update in data.items():
                            if node_name == "general_agent" or not isinstance(node_update, dict):
                                continue
                            for msg in node_update.get("messages") or []:
                                if (
                                    isinstance(msg, AIMessage)
                                    and isinstance(msg.content, str)
                                    and msg.content
                                ):
                                    full_reply += msg.content
                                    stream_metrics.observe_chunk()
                                    output_chunks += 1
                                    await redis_client.publish(
                                        channel,
                                        serialize_event(
                                            {
                                                "type": "token",
                                                "conversation_id": conversation_id,
                                                "message_id": message_id,
                                                "delta": msg.content,
                                            }
                                        ),
                                    )

        except Exception:
            logger.exception("Graph execution failed message_id=%s", message_id)
            stream_metrics.finish(output_tokens or output_chunks, status="error")
            await redis_client.publish(
                channel,
                serialize_event(
                    {
                        "type": "error",
                        "conversation_id": conversation_id,
                        "message_id": message_id,
                        "error": "Something went wrong generating a reply, try again.",
                    }
                ),
            )

            raise

        stream_metrics.finish(output_tokens or output_chunks)

        assistant_message_id = await self.persist_reply(conversation_id, full_reply)

        await redis_client.publish(
            channel,
            serialize_event(
                {
                    "type": "done",
                    "conversation_id": conversation_id,
                    "user_message_id": message_id,
                    "assistant_message_id": assistant_message_id,
                }
            ),
        )

        if is_new_conversation:
            self._schedule_title_generation(conversation_id, content, user_llm_api_key)

    async def handle_transfer_result(self, event_type: str, payload: dict) -> None:

        conversation_id = payload.get("conversation_id")

        transfer_id = payload.get("transfer_id")

        if not conversation_id or not transfer_id:
            logger.error("Transfer result missing correlation identifiers: %s", payload)

            return

        if event_type == "transfer.completed":
            content = (
                f"Done! I've sent {payload.get('amount', 'the requested amount')} "
                f"successfully. Reference: {payload.get('reference', transfer_id)}"
            )

        else:
            content = (
                "The transfer could not be completed. "
                f"{payload.get('reason', 'No money was moved.')}"
            )

        assistant_message_id = await self.persist_reply(conversation_id, content)

        channel = conversation_channel(conversation_id)

        await redis_client.publish(
            channel,
            serialize_event(
                {
                    "type": "transfer_result",
                    "conversation_id": conversation_id,
                    "transfer_id": transfer_id,
                    "status": "completed"
                    if event_type == "transfer.completed"
                    else "failed",
                    "content": content,
                    "assistant_message_id": assistant_message_id,
                }
            ),
        )

    @staticmethod
    async def persist_reply(conversation_id: str, content: str) -> str:

        async with AsyncSessionLocal() as db:
            message = Message(
                conversation_id=conversation_id,
                role="assistant",
                content=content,
            )

            db.add(message)

            await db.commit()

            await db.refresh(message)

            return str(message.id)

    def stop(self):

        self._running = False

    def _send_to_dlq(self, key_bytes, value_bytes, error: str):

        try:
            self.dlq_producer.produce(
                topic="chat.dlq",
                key=key_bytes,
                value=serialize_event(
                    {
                        "original_value": _redact(value_bytes),
                        "error": error,
                    }
                ).encode(),
            )

            self.dlq_producer.flush()

        except Exception as dlq_err:
            logger.critical(
                f"Failed to publish to DLQ, message permanently lost: {dlq_err}"
            )


kafka_manager = KafkaConsumer()
