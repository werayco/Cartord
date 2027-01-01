import asyncio

from contextlib import asynccontextmanager


import sentry_sdk

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from pyfiglet import Figlet


from app.core.config import settings
from app.middleware.rate_limitter import RateLimitMiddleware

from app.routers import search_router

from app.services import elasticsearch_client, kafka_manager

from app.services.telemetry import setup_telemetry
from app.services.redis_client import redis_client


if settings.SENTRY_DSN and "@" in settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        traces_sample_rate=0.01,
        auto_session_tracking=False,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):

    f = Figlet(font="slant")

    print(f.renderText("Search Service"))

    await elasticsearch_client._ensure_index()

    consumer_task = asyncio.create_task(kafka_manager.consume())

    try:
        yield
    finally:
        kafka_manager.stop()
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass
        finally:
            await redis_client.aclose()


app = FastAPI(lifespan=lifespan)

setup_telemetry(app)

app.add_middleware(RateLimitMiddleware, redis_client=redis_client)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ALLOW_ORIGINS],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search_router)


@app.get("/api/v1/error-test")
async def error_test_endpoint():
    result = 1 / 0
    return {"result": result}


@app.get("/api/v1/health")
async def root():

    return {"message": "Welcome to the Search Service", "version": "1.0.0"}
