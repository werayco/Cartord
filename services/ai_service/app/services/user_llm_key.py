import asyncio
import time

import aiohttp

from app.core.config import settings


_cache: dict[str, tuple[str | None, float]] = {}
_locks: dict[str, asyncio.Lock] = {}


async def get_user_groq_key(user_id: str) -> str | None:
    key = str(user_id)
    cached = _cache.get(key)
    if cached and cached[1] > time.monotonic():
        return cached[0]

    async with _locks.setdefault(key, asyncio.Lock()):
        cached = _cache.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        url = f"{settings.AUTH_BASE_URL}/internal/v1/users/{key}/llm-api-key"
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                url, headers={"X-Service-Secret": settings.AUTH_DELEGATION_SECRET}
            ) as response:
                response.raise_for_status()
                data = await response.json()
        user_key = data.get("api_key") if data.get("configured") else None
        _cache[key] = (user_key, time.monotonic() + settings.USER_LLM_KEY_CACHE_SECONDS)
        return user_key


def invalidate_user_llm_key(user_id: str) -> None:
    _cache.pop(str(user_id), None)
