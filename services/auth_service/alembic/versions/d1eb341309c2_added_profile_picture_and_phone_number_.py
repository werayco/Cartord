"""added profile picture and phone number fields to auth table

Revision ID: d1eb341309c2
Revises: 20261029_user_mfa
Create Date: 2026-12-10 13:10:12.330241

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d1eb341309c2"
down_revision: Union[str, None] = "20261029_user_mfa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in ("buyer", "seller")
    }
    for table in ("buyer", "seller"):
        for name in ("phone_number", "profile_picture_url"):
            if name not in columns[table]:
                op.add_column(table, sa.Column(name, sa.String(), nullable=True))


def downgrade() -> None:

    op.drop_column("seller", "profile_picture_url")
    op.drop_column("seller", "phone_number")
    op.drop_column("buyer", "profile_picture_url")
    op.drop_column("buyer", "phone_number")
