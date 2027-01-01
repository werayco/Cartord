import asyncio

from contextlib import asynccontextmanager


import redis

import sentry_sdk

from confluent_kafka import KafkaException

from confluent_kafka.admin import AdminClient

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from pyfiglet import Figlet


from app.core.config import settings

from app.db.redis_client import redis_client

from app.db.session import Base, engine

from app.kafka.consumer import kafka_manager
from app.services.inventory_finalization import reconcile_loop

from app.routers import admin_router, order_router

from app.services.telemetry import setup_telemetry


if settings.SENTRY_DSN and "@" in settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        traces_sample_rate=0.01,
        auto_session_tracking=False,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):

    f = Figlet(font="slant")

    print(f.renderText("Order Service"))

    app.state.redis = redis_client

    app.state.kafka_admin = AdminClient(
        {"bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS}
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    consumer_task = asyncio.create_task(kafka_manager.consume())
    reconciliation_task = asyncio.create_task(reconcile_loop())

    try:
        yield
    finally:
        kafka_manager.stop()
        reconciliation_task.cancel()
        consumer_task.cancel()
        await asyncio.gather(reconciliation_task, consumer_task, return_exceptions=True)
        app.state.redis.close()


app = FastAPI(lifespan=lifespan)

setup_telemetry(app, engine)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ALLOW_ORIGINS],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/error-test")
async def error_test_endpoint():
    result = 1 / 0
    return {"result": result}


@app.get("/api/v1/health")
async def root():

    try:
        app.state.redis.ping()

        redis_status = "connected"

    except redis.exceptions.RedisError:
        redis_status = "disconnected"

    try:
        metadata = await asyncio.to_thread(app.state.kafka_admin.list_topics, timeout=5)

        kafka_status = "connected" if metadata.brokers else "disconnected"

    except KafkaException:
        kafka_status = "disconnected"

    except Exception:
        kafka_status = "disconnected"

    return {
        "message": "Welcome to the Order Service",
        "version": "1.0.0",
        "redis": redis_status,
        "kafka": kafka_status,
    }


app.include_router(order_router)

app.include_router(admin_router)
