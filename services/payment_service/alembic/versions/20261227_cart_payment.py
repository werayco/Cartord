"""Allow payments for multi-item orders without a single SKU."""
from alembic import op
import sqlalchemy as sa

revision = "20261227_cart_payment"
down_revision = "20261222_payment_transfers"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("payment", "sku", nullable=True)


def downgrade():
    if op.get_bind().execute(sa.text("SELECT count(*) FROM payment WHERE sku IS NULL")).scalar_one():
        raise RuntimeError("Cannot downgrade while multi-item payments exist")
    op.alter_column("payment", "sku", nullable=False)
