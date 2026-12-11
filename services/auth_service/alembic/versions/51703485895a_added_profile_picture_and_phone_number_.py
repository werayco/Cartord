"""added profile picture and phone number fields to auth table

Revision ID: 51703485895a
Revises: d1eb341309c2
Create Date: 2026-12-10 13:10:31.946139

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "51703485895a"
down_revision: Union[str, None] = "d1eb341309c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    pass


def downgrade() -> None:

    pass
