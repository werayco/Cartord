import asyncio
from contextlib import asynccontextmanager
import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pyfiglet import Figlet
from app import models
from app.core.config import settings
from app.db.session import Base, engine
from app.kafka.consumer import kafka_manager
from app.routers.payment_router import router as payment_router
from app.routers.transfers import router as transfer_router
from app.routers.exchange_rates import router as exchange_rate_router
from app.services.telemetry import setup_telemetry
from app.services.rate_limit_redis import rate_limit_redis


if settings.SENTRY_DSN and "@" in settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        traces_sample_rate=0.01,
        auto_session_tracking=False,
    )


f = Figlet(font="slant")


@asynccontextmanager
async def lifespan(app: FastAPI):
    delay = 1
    while True:
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            break
        except Exception:
            print(f"Database unavailable; retrying in {delay}s", flush=True)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)

    consumer_task = asyncio.create_task(kafka_manager.consume())

    print(f.renderText("Payment Service"))

    yield

    kafka_manager.stop()

    consumer_task.cancel()

    try:
        await consumer_task

    except asyncio.CancelledError:
        pass

    await rate_limit_redis.aclose()


app = FastAPI(lifespan=lifespan)

setup_telemetry(app, engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ALLOW_ORIGINS],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(transfer_router)
app.include_router(payment_router)
app.include_router(exchange_rate_router)


@app.get("/api/v1/error-test")
async def error_test_endpoint():
    result = 1 / 0
    return {"result": result}


@app.get("/api/v1/health")
async def root():

    return {"message": "Welcome to the Payment Service", "version": "1.0.0"}
