import asyncio
import os
from typing import Any
from groq import AsyncGroq
import redis.asyncio as redis
import asyncpg
from confluent_kafka.admin import AdminClient


async def check_groq() -> dict[str, Any]:
    try:
        await AsyncGroq(api_key=os.environ["LLM_API_KEY"]).models.list()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def check_redis() -> dict[str, Any]:
    try:
        client = redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
        await client.ping()
        await client.aclose()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def check_postgres() -> dict[str, Any]:
    try:
        database_url = os.environ["DATABASE_URL"].replace(
            "postgresql+asyncpg://", "postgresql://", 1
        )
        conn = await asyncpg.connect(database_url)
        await conn.execute("SELECT 1")
        await conn.close()
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def check_kafka() -> dict[str, Any]:
    try:
        servers = os.environ.get(
            "KAFKA_BOOTSTRAP_SERVERS",
            os.environ.get("KAFKA_BOOTSTRAP_SERVER", "kafka:9092"),
        )
        await asyncio.to_thread(
            lambda: AdminClient({"bootstrap.servers": servers}).list_topics(timeout=5)
        )
        return {"status": "healthy"}
    except Exception as exc:
        return {"status": "unhealthy", "error": str(exc)}


async def get_readiness() -> dict[str, Any]:
    groq, kafka, redis, postgres = await asyncio.gather(
        check_groq(), check_kafka(), check_redis(), check_postgres()
    )
    checks = {"groq": groq, "kafka": kafka, "redis": redis, "postgres": postgres}
    return {
        "status": "ready"
        if all(c["status"] == "healthy" for c in checks.values())
        else "degraded",
        "checks": checks,
    }
