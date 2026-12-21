from contextlib import asynccontextmanager


import redis

import sentry_sdk

from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from pyfiglet import Figlet


from app.controllers.seller_controller import SellerController

from app.core.config import settings

from app.db.redis_client import redis_client

from app.db.session import Base, engine

from app.routers import (
    admin_router,
    buyer_router,
    internal_router,
    seller_router,
    password_reset_router,
    google_oauth_router,
)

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

    print(f.renderText("Auth Service"))

    app.state.redis = redis_client

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    response = await SellerController.run()

    print(response)

    yield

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


@app.get("/api/v1/health")
async def root():

    try:
        app.state.redis.ping()

        redis_status = "connected"

    except redis.exceptions.RedisError:
        redis_status = "disconnected"

    return {
        "message": "Welcome to the Auth Service",
        "version": "1.0.0",
        "redis": redis_status,
    }


app.include_router(seller_router)

app.include_router(buyer_router)
from app.routers.preferences import router as preferences_router
app.include_router(preferences_router)
from app.routers.manual_transfer import router as manual_transfer_router
app.include_router(manual_transfer_router)

app.include_router(admin_router)

app.include_router(internal_router)

app.include_router(password_reset_router)

app.include_router(google_oauth_router)
