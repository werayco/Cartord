import asyncio
import os
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["health"])


async def _check_groq() -> dict[str, Any]:
    try:
        from groq import AsyncGroq

        client = AsyncGroq(api_key=os.environ["LLM_API_KEY"])
        await client.models.list()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def _check_redis() -> dict[str, Any]:
    try:
        import redis.asyncio as redis

        client = redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
        await client.ping()
        await client.aclose()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def _check_postgres() -> dict[str, Any]:
    try:
        import asyncpg

        conn = await asyncpg.connect(os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1))
        await conn.execute("SELECT 1")
        await conn.close()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def _check_kafka() -> dict[str, Any]:
    try:
        from confluent_kafka.admin import AdminClient

        bootstrap_servers = os.environ.get(
            "KAFKA_BOOTSTRAP_SERVERS",
            os.environ.get("KAFKA_BOOTSTRAP_SERVER", "kafka:9092"),
        )

        def fetch_metadata() -> None:
            client = AdminClient({"bootstrap.servers": bootstrap_servers})
            client.list_topics(timeout=5)

        await asyncio.to_thread(fetch_metadata)
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


@router.get("/ready")
async def readiness() -> dict[str, Any]:
    groq, kafka, redis, postgres = await asyncio.gather(
        _check_groq(), _check_kafka(), _check_redis(), _check_postgres()
    )
    checks = {"groq": groq, "kafka": kafka, "redis": redis, "postgres": postgres}
    healthy = all(item["status"] == "healthy" for item in checks.values())
    return {"status": "ready" if healthy else "degraded", "checks": checks}
