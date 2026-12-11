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

    op.add_column("buyer", sa.Column("phone_number", sa.String(), nullable=True))
    op.add_column("buyer", sa.Column("profile_picture_url", sa.String(), nullable=True))
    op.add_column("seller", sa.Column("phone_number", sa.String(), nullable=True))
    op.add_column(
        "seller", sa.Column("profile_picture_url", sa.String(), nullable=True)
    )


def downgrade() -> None:

    op.drop_column("seller", "profile_picture_url")
    op.drop_column("seller", "phone_number")
    op.drop_column("buyer", "profile_picture_url")
    op.drop_column("buyer", "phone_number")
