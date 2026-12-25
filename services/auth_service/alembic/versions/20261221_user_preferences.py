"""Add explicit shopping preferences and resumable buyer onboarding."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261221_user_preferences"
down_revision = "20261217_add_email_verification"
branch_labels = None
depends_on = None


def upgrade():
    # Auth's local startup also uses metadata.create_all.
    if sa.inspect(op.get_bind()).has_table("user_preferences"):
        return
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("buyer.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("preferred_name", sa.String(80), nullable=False, server_default=""),
        sa.Column("country", sa.String(80), nullable=False, server_default=""),
        sa.Column("currency", sa.String(3), nullable=False, server_default=""),
        sa.Column("preferences", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("onboarding_status", sa.String(20), nullable=False, server_default="not_started"),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_table("user_preferences")
