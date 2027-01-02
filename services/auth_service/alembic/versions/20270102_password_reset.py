from alembic import op
import sqlalchemy as sa

revision = "20270102_password_reset"
down_revision = "20270101_seller_preferences"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "password_reset_tokens",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("role", sa.String(10), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("password_reset_tokens")
