"""Persist inventory finalization; historical orders are not replayed."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261231_stock_finalization"
down_revision = "c8f4e3a9d21b"
branch_labels = None
depends_on = None


def upgrade():
    # Local startup may have created the additive table already.
    if sa.inspect(op.get_bind()).has_table("inventory_finalizations"):
        return
    op.create_table("inventory_finalizations",
        sa.Column("order_id", sa.Uuid(), primary_key=True),
        sa.Column("operation_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("items", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("error", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    raise RuntimeError("Inventory operation receipts must be retained to prevent duplicate stock mutations")
