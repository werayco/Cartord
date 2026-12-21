"""Add encrypted per-user LLM API keys."""

from alembic import op
import sqlalchemy as sa


revision = "20261215_add_llm_api_key"
down_revision = "51703485895a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("llm_api_key"):
        op.create_table(
            "llm_api_key",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("provider", sa.String(length=32), nullable=False),
            sa.Column("encrypted_api_key", sa.String(length=512), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["buyer.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id"),
        )
    indexes = {index["name"] for index in inspector.get_indexes("llm_api_key")}
    if "ix_llm_api_key_user_id" not in indexes:
        op.create_index("ix_llm_api_key_user_id", "llm_api_key", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_llm_api_key_user_id", table_name="llm_api_key")
    op.drop_table("llm_api_key")
