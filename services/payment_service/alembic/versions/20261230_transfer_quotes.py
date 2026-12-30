"""Persist reviewed display-currency quotes without changing existing transfers."""
from alembic import op
import sqlalchemy as sa

revision = "20261230_transfer_quotes"
down_revision = "20261230_exchange_rates"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("transfer_quotes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sender_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_name", sa.Text(), nullable=True),
        sa.Column("input_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("input_currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("amount_ngn", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transfer_id", sa.Uuid(), nullable=True, unique=True),
        sa.Column("otp_last_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_transfer_quotes_sender_id", "transfer_quotes", ["sender_id"])


def downgrade():
    raise RuntimeError("Automatic downgrade disabled to preserve transfer audit records")
