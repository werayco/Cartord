import asyncio
from contextlib import asynccontextmanager
from app.services.finalization_consumer import kafka_manager


import sentry_sdk

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from pyfiglet import Figlet


from app.core.config import settings

from app.db.session import Base, engine

from app.routers import admin_router, inventory_router
from app.routers.wishlist import wishlist_router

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

    print(f.renderText("Inventory Service"))

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    consumer_task = asyncio.create_task(kafka_manager.consume())
    try:
        yield
    finally:
        kafka_manager.stop()
        consumer_task.cancel()
        await asyncio.gather(consumer_task, return_exceptions=True)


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

    return {"message": "Welcome to the Inventory Service", "version": "1.0.0"}


app.include_router(inventory_router)
app.include_router(wishlist_router)

app.include_router(admin_router)
