"""Store recipient names on transfers; older rows can be backfilled offline."""
from alembic import op
import sqlalchemy as sa

revision = "20261228_transfer_name"
down_revision = "20261227_transfer_directory"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("wallet_transfers", sa.Column("recipient_name", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("wallet_transfers", "recipient_name")
