import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.schemas import AIMessageFeedbackCreate
from app.core.utils import get_user
from app.db.session import get_db
from app.models.ai_message_feedback import AIMessageFeedback, FeedbackValue
from app.models.conversation import Conversation
from app.models.message import Message, MessageRole


router = APIRouter(prefix="/api/v1", tags=["ai-message-feedback"])


@router.post("/conversations/{conversation_id}/messages/{message_id}/feedback")
async def submit_ai_message_feedback(
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    body: AIMessageFeedbackCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_user),
):
    user_id = uuid.UUID(current_user["id"])
    message_result = await db.execute(
        select(Message).join(Conversation, Conversation.id == Message.conversation_id).where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Conversation.user_id == user_id,
            Message.role == MessageRole.assistant,
        )
    )
    message = message_result.scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=404, detail="AI message not found")

    feedback_result = await db.execute(
        select(AIMessageFeedback).where(AIMessageFeedback.message_id == message_id)
    )
    feedback = feedback_result.scalar_one_or_none()
    if feedback is None:
        feedback = AIMessageFeedback(
            user_id=user_id,
            conversation_id=conversation_id,
            message_id=message_id,
            ai_content=message.content,
            feedback=FeedbackValue(body.feedback),
        )
        db.add(feedback)
    else:
        feedback.feedback = FeedbackValue(body.feedback)
        feedback.ai_content = message.content

    await db.commit()
    await db.refresh(feedback)
    return {
        "id": str(feedback.id),
        "conversation_id": str(feedback.conversation_id),
        "message_id": str(feedback.message_id),
        "feedback": feedback.feedback.value,
    }
