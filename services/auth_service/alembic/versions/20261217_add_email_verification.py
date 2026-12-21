"""Add verification state to buyer and seller accounts."""

from alembic import op
import sqlalchemy as sa


revision = "20261217_add_email_verification"
down_revision = "20261215_add_llm_api_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table_name in ("buyer", "seller"):
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        if "is_verified" not in columns:
            op.add_column(
                table_name,
                sa.Column(
                    "is_verified",
                    sa.Boolean(),
                    server_default=sa.false(),
                    nullable=False,
                ),
            )


def downgrade() -> None:
    op.drop_column("seller", "is_verified")
    op.drop_column("buyer", "is_verified")
