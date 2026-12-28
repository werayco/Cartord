"""Store all checkout items under one order ID."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261227_order_items"
down_revision = "7c4d29d1afe8"
branch_labels = None
depends_on = None


def upgrade():
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("order")}
    if "order_items" not in columns:
        op.add_column("order", sa.Column("order_items", postgresql.JSONB(), nullable=True))
    # Historical product names are not in this database; retain the SKU as label.
    op.execute('''UPDATE "order" SET order_items = jsonb_build_array(jsonb_build_object(
        'sku', sku, 'item_name', sku, 'item_quantity', quantity,
        'item_amount', unit_price * quantity, 'seller_id', seller_id::text))
        WHERE order_items IS NULL OR order_items = '[]'::jsonb''')
    op.alter_column("order", "order_items", nullable=False)
    op.alter_column("order", "sku", nullable=True)
    op.alter_column("order", "unit_price", nullable=True)


def downgrade():
    # A grouped order cannot be represented in the previous one-SKU schema.
    count = op.get_bind().execute(sa.text(
        'SELECT count(*) FROM "order" WHERE sku IS NULL OR unit_price IS NULL'
    )).scalar_one()
    if count:
        raise RuntimeError("Cannot downgrade while multi-item orders exist")
    op.alter_column("order", "sku", nullable=False)
    op.alter_column("order", "unit_price", nullable=False)
    op.drop_column("order", "order_items")
