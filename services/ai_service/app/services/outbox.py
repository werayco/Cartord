from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import OutboxEvent
from app.db.session import AsyncSessionLocal


async def enqueue_event(
    db: AsyncSession,
    event_type: str,
    conversation_id: UUID,
    payload: dict,
) -> str:
    """Persist an AI event; Debezium publishes it to Kafka."""
    payload = {**payload, "conversation_id": str(conversation_id)}
    event = OutboxEvent(
        event_type=event_type,
        conversation_id=conversation_id,
        payload=payload,
    )
    db.add(event)
    await db.flush()
    return str(event.id)


async def enqueue_ai_event(event_type: str, state: dict, payload: dict) -> str:
    """Write a durable event and commit it before the graph continues."""
    conversation_id = state.get("conversation_id")
    if not conversation_id:
        raise ValueError("conversation_id is required for transfer events")
    async with AsyncSessionLocal() as db:
        event_id = await enqueue_event(db, event_type, conversation_id, payload)
        await db.commit()
        return event_id
