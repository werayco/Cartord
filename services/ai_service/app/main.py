import asyncio

from contextlib import asynccontextmanager

import sentry_sdk

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from pyfiglet import Figlet

from app.core.config import settings

from app.db.session import Base, engine

from app.kafka.consumer import kafka_manager

from app.services.prompt_injection_guard import warm_up_prompt_guard

from app.routers.document import router as document_router

from app.routers.readiness import router as readiness_router

from app.routers.conversation import router as conversation_router

from app.routers.ai_message_feedback import router as ai_message_feedback_router

from app.routers.websocket_router import router as chat_router

from app.services.ingest_internal_data import ingest_internal_data

from app.services.telemetry import setup_telemetry


if settings.SENTRY_DSN and "@" in settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        traces_sample_rate=0.01,
        auto_session_tracking=False,
    )


f = Figlet(font="slant")


@asynccontextmanager
async def lifespan(app: FastAPI):

    print(f.renderText("AI Service"))

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await ingest_internal_data()

    consumer_task = asyncio.create_task(kafka_manager.consume())

    await warm_up_prompt_guard()

    yield

    kafka_manager.stop()

    consumer_task.cancel()

    try:
        await consumer_task

    except asyncio.CancelledError:
        pass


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

    return {"message": "Welcome to the AI Service", "version": "1.0.0"}


app.include_router(document_router)

app.include_router(chat_router)

app.include_router(conversation_router)

app.include_router(ai_message_feedback_router)

app.include_router(readiness_router)
