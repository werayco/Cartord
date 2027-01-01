"""Add display-only exchange rates; no balance or payment data is changed."""
from alembic import op
import sqlalchemy as sa

revision = "20261230_exchange_rates"
down_revision = "20261228_transfer_name"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "exchange_rates",
        sa.Column("base", sa.String(3), primary_key=True),
        sa.Column("quote", sa.String(3), primary_key=True),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rate > 0", name="ck_exchange_rate_positive"),
    )
    # The seller model previously used INTEGER, losing fractional NGN credits.
    # Widening preserves all existing integer balances; no conversion to USD.
    for column in ("initial_amount", "current_balance"):
        op.alter_column("seller_wallet", column, type_=sa.Numeric(18, 2),
                        postgresql_using=f"{column}::numeric(18,2)")


def downgrade():
    raise RuntimeError("Automatic downgrade disabled: preserve accepted exchange rates.")
