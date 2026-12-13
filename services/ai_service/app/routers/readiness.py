import asyncio
from typing import Any

import asyncpg
import redis.asyncio as redis
from fastapi import APIRouter
from groq import AsyncGroq

from app.core.config import settings

router = APIRouter(prefix="/api/v1", tags=["health"])


async def _check_llm() -> dict[str, Any]:
    try:
        provider = settings.LLM_PROVIDER.lower()
        if provider == "groq":
            await AsyncGroq(api_key=settings.LLM_API_KEY).models.list()
        elif provider == "gemini":
            from google import genai

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            await client.aio.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL, contents="readiness check"
            )
        else:
            return {"status": "unhealthy", "error": f"Unsupported provider: {provider}"}
        return {"status": "healthy", "provider": provider}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def _check_redis() -> dict[str, Any]:
    client = None
    try:
        client = redis.Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
        await client.ping()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}
    finally:
        if client is not None:
            await client.aclose()


async def _check_postgres() -> dict[str, Any]:
    try:
        url = settings.AI_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)
        conn = await asyncpg.connect(url)
        await conn.execute("SELECT 1")
        await conn.close()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def _check_kafka() -> dict[str, Any]:
    try:
        from confluent_kafka.admin import AdminClient

        def fetch_metadata() -> None:
            AdminClient({"bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS}).list_topics(timeout=5)

        await asyncio.to_thread(fetch_metadata)
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


@router.get("/ready")
async def readiness() -> dict[str, Any]:
    llm, kafka, redis_check, postgres = await asyncio.gather(
        _check_llm(), _check_kafka(), _check_redis(), _check_postgres()
    )
    checks = {"llm": llm, "kafka": kafka, "redis": redis_check, "postgres": postgres}
    healthy = all(item["status"] == "healthy" for item in checks.values())
    return {"status": "ready" if healthy else "degraded", "checks": checks}
