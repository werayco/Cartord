"""changed customer and seller wallet initial_amount and current_balance data type from int to float

Revision ID: f6b1e0b36966
Revises: 289f7895b991
Create Date: 2026-09-03 12:35:39.299627

"""

from collections.abc import Sequence

revision: str = "f6b1e0b36966"
down_revision: str | None = "289f7895b991"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
