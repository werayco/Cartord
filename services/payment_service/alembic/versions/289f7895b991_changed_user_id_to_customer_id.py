"""changed user_id to customer_id

Revision ID: 289f7895b991
Revises:
Create Date: 2026-08-15 16:00:52.878694

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "289f7895b991"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_wallet", sa.Column("customer_id", sa.Uuid(), nullable=False))
    op.drop_index("ix_user_wallet_user_id", table_name="user_wallet")
    op.create_index(
        op.f("ix_user_wallet_customer_id"), "user_wallet", ["customer_id"], unique=True
    )
    op.drop_column("user_wallet", "user_id")


def downgrade() -> None:
    op.add_column(
        "user_wallet",
        sa.Column("user_id", sa.UUID(), autoincrement=False, nullable=False),
    )
    op.drop_index(op.f("ix_user_wallet_customer_id"), table_name="user_wallet")
    op.create_index("ix_user_wallet_user_id", "user_wallet", ["user_id"], unique=True)
    op.drop_column("user_wallet", "customer_id")
