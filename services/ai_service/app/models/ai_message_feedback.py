import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class FeedbackValue(str, enum.Enum):
    good = "good"
    bad = "bad"


class AIMessageFeedback(Base):
    __tablename__ = "ai_message_feedback"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    ai_content: Mapped[str] = mapped_column(String, nullable=False)
    feedback: Mapped[FeedbackValue] = mapped_column(
        Enum(FeedbackValue, name="ai_message_feedback_value"), nullable=False
    )
