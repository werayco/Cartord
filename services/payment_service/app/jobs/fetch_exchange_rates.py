"""Run once: python -m app.jobs.fetch_exchange_rates. No migrations at startup."""
import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


async def run():
    from app.core.config import settings
    from app.db.session import AsyncSessionLocal, engine
    from app.services.exchange_rates import fetch_payload, save_rate, validate_rate

    try:
        payload = await fetch_payload(settings.EXCHANGE_RATE_API_KEY,
                                      settings.EXCHANGE_RATE_TIMEOUT_SECONDS,
                                      settings.EXCHANGE_RATE_FETCH_ATTEMPTS)
        now = datetime.now(timezone.utc)
        rate, updated = validate_rate(payload, now, settings.EXCHANGE_RATE_MAX_AGE_HOURS)
        async with AsyncSessionLocal() as db:
            await save_rate(db, rate, updated, now, settings.EXCHANGE_RATE_MAX_JUMP)
        logger.info("USD/NGN display rate saved")
    finally:
        await engine.dispose()


def main():
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(asyncio.wait_for(run(), timeout=110))
        return 0
    except Exception as error:
        logger.error("Exchange rate job failed (%s); accepted rate retained", type(error).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
