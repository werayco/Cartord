"""Add seller_id without deleting the order outbox."""
from alembic import op
import sqlalchemy as sa

revision = "7c4d29d1afe8"
down_revision = "20260902_failed_order_status"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if "seller_id" not in {c["name"] for c in inspector.get_columns("order")}:
        op.add_column("order", sa.Column("seller_id", sa.Uuid(), nullable=True))
    if "ix_order_seller_id" not in {i["name"] for i in inspector.get_indexes("order")}:
        op.create_index("ix_order_seller_id", "order", ["seller_id"], unique=False)


def downgrade():
    op.drop_index("ix_order_seller_id", table_name="order")
    op.drop_column("order", "seller_id")
