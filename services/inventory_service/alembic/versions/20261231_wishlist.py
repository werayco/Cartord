from alembic import op
import sqlalchemy as sa

revision = "20261231_wishlist"
down_revision = "20261231_stock_finalization"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("wishlist"):
        return
    op.create_table("wishlist",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(50), sa.ForeignKey("inventory.sku", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "sku", name="uq_wishlist_user_sku"))
    op.create_index("ix_wishlist_user_id", "wishlist", ["user_id"])


def downgrade():
    op.drop_table("wishlist")
