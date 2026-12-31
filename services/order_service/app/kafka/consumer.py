"""Retry from the last committed Kafka offset; never acknowledge failed DB work."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from confluent_kafka import Consumer
from opentelemetry.instrumentation.confluent_kafka import ConfluentKafkaInstrumentor
from opentelemetry.trace import get_tracer_provider
from app.core.config import settings
from app.core.logging import logger
from app.db.session import AsyncSessionLocal


def event_type(message):
    for key, value in message.headers() or []:
        if key == "eventType":
            return value.decode() if isinstance(value, bytes) else value
    return None


class KafkaConsumer:
    def __init__(self):
        self._running = False

    async def handle(self, message):
        from app.controllers.order_controller import OrderController
        from app.services.inventory_finalization import acknowledge
        kind = event_type(message)
        handler = None
        if message.topic() == "payment":
            handler = {"payment.succeeded": OrderController.confirm_order,
                       "payment.failed": OrderController.fail_order,
                       "order.failed": OrderController.fail_order}.get(kind)
        elif message.topic() == "inventory" and kind == "inventory.finalization.result":
            handler = acknowledge
        if handler:
            payload = json.loads(message.value())
            async with AsyncSessionLocal() as db:
                await handler(payload, db)

    async def consume(self):
        self._running = True
        delay = 1
        while self._running:
            consumer = None
            message = None
            # Poll, commit, and close share one thread; shutdown does not race poll.
            executor = ThreadPoolExecutor(max_workers=1)
            loop = asyncio.get_running_loop()
            try:
                consumer = Consumer({
                    "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                    "group.id": "order-service",
                    "auto.offset.reset": "earliest",
                    "enable.auto.commit": False,
                    "enable.auto.offset.store": False,
                })
                consumer = ConfluentKafkaInstrumentor().instrument_consumer(consumer, tracer_provider=get_tracer_provider())
                consumer.subscribe(["payment", "inventory"])
                while self._running:
                    message = await loop.run_in_executor(executor, consumer.poll, 1.0)
                    if message is None:
                        continue
                    if message.error():
                        raise RuntimeError("Kafka poll failed")
                    await asyncio.wait_for(self.handle(message), timeout=30)
                    result = await loop.run_in_executor(executor, partial(consumer.commit, message=message, asynchronous=False))
                    if any(partition.error for partition in result or []):
                        raise RuntimeError("Kafka offset commit failed")
                    delay = 1
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Consumer failed; offset retained for retry (delay=%ss, topic=%s, partition=%s, offset=%s)",
                    delay, message.topic() if message else None, message.partition() if message else None,
                    message.offset() if message else None)
            finally:
                if consumer is not None:
                    try:
                        await loop.run_in_executor(executor, consumer.close)
                    except Exception:
                        logger.exception("Consumer close failed")
                executor.shutdown(wait=True)
            if self._running:
                await asyncio.sleep(delay)
                delay = min(30, delay * 2)

    def stop(self):
        self._running = False


kafka_manager = KafkaConsumer()
