import asyncio

import json

import logging


from confluent_kafka import Consumer, Producer, TopicPartition
from fastapi import HTTPException
from pydantic import ValidationError

from opentelemetry.instrumentation.confluent_kafka import ConfluentKafkaInstrumentor

from opentelemetry.trace import get_tracer_provider


from app.controllers.payment_controller import PaymentProcessorController

from app.core.config import settings

from app.db.session import AsyncSessionLocal


logger = logging.getLogger(__name__)


class KafkaConsumer:
    def __init__(self):

        inst = ConfluentKafkaInstrumentor()

        tracer_provider = get_tracer_provider()

        consumer = Consumer(
            {
                "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                "group.id": "payment-service",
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

        self.consumer.subscribe(["order", "auth", "chat", "payment"])

        self._running = True

        loop = asyncio.get_event_loop()

        try:
            while self._running:
                msg = self.consumer.poll(0)

                if msg is None:
                    await asyncio.sleep(0.1)
                    continue

                if msg.error():
                    logger.error(f"Kafka error: {msg.error()}")

                    continue

                key_bytes = msg.key()

                value_bytes = msg.value()

                event_type = self._event_type(msg)

                try:
                    value = json.loads(value_bytes.decode("utf-8")) if value_bytes else {}
                except (UnicodeDecodeError, json.JSONDecodeError) as e:
                    logger.error("Malformed Kafka message at offset %s: %s", msg.offset(), e)
                    await loop.run_in_executor(
                        None, self._send_to_dlq, msg.topic(), key_bytes, value_bytes, str(e)
                    )
                    await loop.run_in_executor(None, self.consumer.commit, msg)
                    continue

                try:

                    if event_type == "order.created":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.process_payment(value, db)

                    elif event_type == "transfer.initiate.requested":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.process_transfer_request(
                                value, db
                            )

                    elif event_type == "transfer.confirm.requested":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.process_transfer_confirmation(
                                value, db
                            )

                    elif event_type == "transfer.execute.requested" and msg.topic() == "payment":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.process_authorized_transfer(value, db)

                    elif event_type == "buyer.registered":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.create_buyer_wallet_from_event(
                                value, db
                            )

                    elif event_type == "seller.registered":
                        async with AsyncSessionLocal() as db:
                            await PaymentProcessorController.create_seller_wallet_from_event(
                                value, db
                            )

                    else:
                        logger.info(f"Ignoring event type: {event_type}")

                    await loop.run_in_executor(None, self.consumer.commit, msg)

                except (HTTPException, ValidationError, ValueError) as error:
                    logger.error("Rejected %s: %s", event_type, type(error).__name__)
                    try:
                        await loop.run_in_executor(None, self._send_to_dlq, msg.topic(), key_bytes, value_bytes, type(error).__name__)
                        await loop.run_in_executor(None, self.consumer.commit, msg)
                    except Exception:
                        self.consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                        await asyncio.sleep(5)
                except Exception:
                    # Do not acknowledge transient database/service failures.
                    # The message remains durable in Kafka and will be retried
                    # after the consumer restarts or the process recovers.
                    logger.exception(
                        "Transient failure processing %s at offset %s; leaving it uncommitted",
                        event_type,
                        msg.offset(),
                    )
                    self.consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                    await asyncio.sleep(5)

        finally:
            self.consumer.close()

    def stop(self):

        self._running = False

    def _send_to_dlq(self, source_topic: str, key_bytes, value_bytes, error: str):

        try:
            delivered = []
            def delivery(err, message):
                delivered.append(err)
            self.dlq_producer.produce(
                topic=f"{source_topic}.dlq",
                key=key_bytes,
                value=json.dumps(
                    {
                        "original_value": value_bytes.decode(errors="replace")
                        if value_bytes
                        else None,
                        "error": error,
                    }
                ).encode(),
                on_delivery=delivery,
            )

            remaining = self.dlq_producer.flush(10)
            if remaining or not delivered or delivered[0] is not None:
                raise RuntimeError("DLQ delivery not confirmed")

        except Exception as dlq_err:
            logger.critical(
                f"Failed to publish to DLQ; message will be retried: {dlq_err}"
            )
            raise


kafka_manager = KafkaConsumer()
