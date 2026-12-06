"""changed embed dimension from 1536 to 3072

Revision ID: 29eb77c7fe13
Revises:
Create Date: 2026-08-26 15:12:11.454564

"""

from collections.abc import Sequence

import pgvector
from alembic import op

revision: str = "29eb77c7fe13"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "documents",
        "embedding",
        existing_type=pgvector.sqlalchemy.vector.VECTOR(dim=1536),
        type_=pgvector.sqlalchemy.vector.VECTOR(dim=3072),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "documents",
        "embedding",
        existing_type=pgvector.sqlalchemy.vector.VECTOR(dim=3072),
        type_=pgvector.sqlalchemy.vector.VECTOR(dim=1536),
        existing_nullable=False,
    )
