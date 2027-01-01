import asyncio
import logging
from uuid import UUID

from redis.exceptions import RedisError
from app.services.rate_limit_redis import rate_limit_redis

logger = logging.getLogger(__name__)


async def invalidate_currency(user_id):
    key = f"cartord:user:display-currency:v1:{UUID(str(user_id))}"
    try:
        await asyncio.wait_for(rate_limit_redis.delete(key), timeout=0.25)
    except (RedisError, asyncio.TimeoutError):
        # A committed preference update must succeed even during a Redis outage.
        # AI cache entries expire after five minutes as a fallback.
        logger.warning("Currency cache invalidation unavailable")
