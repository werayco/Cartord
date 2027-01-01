import asynciofrom contextlib import asynccontextmanagerimport sentry_sdkfrom fastapi import FastAPIfrom pyfiglet import Figletfrom app.core.config import settingsfrom app.kafka.consumer import kafka_managerfrom app.services.telemetry import setup_telemetryif settings.SENTRY_DSN and "@" in settings.SENTRY_DSN:    sentry_sdk.init(        dsn=settings.SENTRY_DSN,        traces_sample_rate=0.01,        auto_session_tracking=False,    )f = Figlet(font="slant")@asynccontextmanagerasync def lifespan(app: FastAPI):    consumer_task = asyncio.create_task(kafka_manager.consume())    print(f.renderText("Notification Service"))    yield    kafka_manager.stop()    consumer_task.cancel()    try:        await consumer_task    except asyncio.CancelledError:        passapp = FastAPI(lifespan=lifespan)setup_telemetry(app)@app.get("/api/v1/error-test")
async def error_test_endpoint():
    result = 1 / 0
    return {"result": result}


@app.get("/api/v1/health")async def root():    return {"message": "Welcome to the Notification Service", "version": "1.0.0"}