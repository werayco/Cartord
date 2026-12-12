from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import UserMemory
from app.services.embedding_model import encode_text


async def save_memory(user_id: UUID, content: str, db: AsyncSession) -> UserMemory:
    embedding = (await encode_text(content))[0]
    memory = UserMemory(
        user_id=user_id,
        content=content.strip(),
        embedding=list(embedding),
    )
    db.add(memory)
    await db.commit()
    await db.refresh(memory)
    return memory


async def search_memories(
    user_id: UUID,
    query: str,
    db: AsyncSession,
    limit: int = 5,
) -> list[UserMemory]:
    embedding = (await encode_text(query))[0]
    result = await db.scalars(
        select(UserMemory)
        .where(UserMemory.user_id == user_id)
        .order_by(UserMemory.embedding.cosine_distance(embedding))
        .limit(limit)
    )
    return list(result.all())


async def delete_memory(user_id: UUID, query: str, db: AsyncSession) -> int:
    memories = await search_memories(user_id, query, db, limit=1)
    if not memories:
        return 0
    await db.delete(memories[0])
    await db.commit()
    return 1
