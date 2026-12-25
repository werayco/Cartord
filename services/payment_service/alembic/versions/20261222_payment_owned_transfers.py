"""Payment-owned OTP attempts and exact buyer wallet balances.

Revision ID: 20261222_payment_transfers
Revises: f6b1e0b36966
"""
from alembic import op
import sqlalchemy as sa

revision = "20261222_payment_transfers"
down_revision = "f6b1e0b36966"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    # Existing deployments created these tables through application startup.
    from app.models import Transfer, OutboxEvent
    Transfer.__table__.create(bind, checkfirst=True)
    OutboxEvent.__table__.create(bind, checkfirst=True)
    columns = {column["name"] for column in sa.inspect(bind).get_columns("wallet_transfers")}
    if "otp_attempts" not in columns:
        op.add_column("wallet_transfers", sa.Column("otp_attempts", sa.Integer(), nullable=False, server_default="0"))
    for column in ("initial_amount", "current_balance"):
        op.alter_column("user_wallet", column, type_=sa.Numeric(18, 2),
                        postgresql_using=f"{column}::numeric(18,2)")


def downgrade():
    # Preserve exact balances: converting back to integer would destroy cents.
    op.drop_column("wallet_transfers", "otp_attempts")
