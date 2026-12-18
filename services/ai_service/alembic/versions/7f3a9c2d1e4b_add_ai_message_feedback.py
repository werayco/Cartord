"""add AI message feedback

Revision ID: 7f3a9c2d1e4b
Revises: 1dfe3f01d1c2
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "7f3a9c2d1e4b"
down_revision: str | None = "1dfe3f01d1c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    feedback_enum = postgresql.ENUM("good", "bad", name="ai_message_feedback_value")
    feedback_enum.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "ai_message_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ai_content", sa.String(), nullable=False),
        sa.Column("feedback", feedback_enum, nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("message_id"),
    )
    op.create_index("ix_ai_message_feedback_user_id", "ai_message_feedback", ["user_id"])
    op.create_index("ix_ai_message_feedback_conversation_id", "ai_message_feedback", ["conversation_id"])
    op.create_index("ix_ai_message_feedback_message_id", "ai_message_feedback", ["message_id"])


def downgrade() -> None:
    op.drop_table("ai_message_feedback")
    postgresql.ENUM(name="ai_message_feedback_value").drop(op.get_bind(), checkfirst=True)
