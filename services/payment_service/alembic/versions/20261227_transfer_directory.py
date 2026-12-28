"""Transfer conversation references (revision ID retained for existing installations)."""
from alembic import op
import sqlalchemy as sa

revision = "20261227_transfer_directory"
down_revision = "20261227_cart_payment"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {c["name"] for c in sa.inspect(bind).get_columns("wallet_transfers")}
    if "conversation_id" not in columns:
        op.add_column("wallet_transfers", sa.Column("conversation_id", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("wallet_transfers", "conversation_id")
