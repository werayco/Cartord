"""Persist inventory finalization; historical orders are not replayed."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261231_stock_finalization"
down_revision = "20261227_order_items"
branch_labels = None
depends_on = None


def upgrade():
    # Local startup may have created the additive table already.
    if sa.inspect(op.get_bind()).has_table("order_inventory_operations"):
        return
    op.create_table("order_inventory_operations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("order.id"), nullable=False, unique=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("items", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(100), nullable=True),
    )


def downgrade():
    raise RuntimeError("Inventory operation receipts must be retained to prevent duplicate stock mutations")
