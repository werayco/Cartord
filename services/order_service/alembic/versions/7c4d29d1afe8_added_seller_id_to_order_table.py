"""added seller id to order table

Revision ID: 7c4d29d1afe8
Revises: 20260902_failed_order_status
Create Date: 2026-09-03 11:32:29.627831

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7c4d29d1afe8"
down_revision: str | None = "20260902_failed_order_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_outbox_events_aggregate_id", table_name="outbox_events")
    op.drop_index("ix_outbox_events_available_at", table_name="outbox_events")
    op.drop_index("ix_outbox_events_event_type", table_name="outbox_events")
    op.drop_index("ix_outbox_events_status", table_name="outbox_events")
    op.drop_table("outbox_events")
    op.add_column("order", sa.Column("seller_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_order_seller_id"), "order", ["seller_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_order_seller_id"), table_name="order")
    op.drop_column("order", "seller_id")
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.UUID(), autoincrement=False, nullable=False),
        sa.Column(
            "event_type", sa.VARCHAR(length=255), autoincrement=False, nullable=False
        ),
        sa.Column(
            "aggregate_id", sa.VARCHAR(length=255), autoincrement=False, nullable=False
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("status", sa.VARCHAR(length=50), autoincrement=False, nullable=False),
        sa.Column("attempts", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "available_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "published_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
        sa.Column("last_error", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="outbox_events_pkey"),
    )
    op.create_index(
        "ix_outbox_events_status", "outbox_events", ["status"], unique=False
    )
    op.create_index(
        "ix_outbox_events_event_type", "outbox_events", ["event_type"], unique=False
    )
    op.create_index(
        "ix_outbox_events_available_at", "outbox_events", ["available_at"], unique=False
    )
    op.create_index(
        "ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"], unique=False
    )
