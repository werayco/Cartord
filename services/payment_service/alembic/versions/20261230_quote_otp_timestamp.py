"""Repair quote tables created before the OTP resend timestamp was added."""
from alembic import op

revision = "20261230_quote_otp_timestamp"
down_revision = "20261230_transfer_quotes"
branch_labels = None
depends_on = None


def upgrade():
    # Fresh installations already have this column in the table-creation
    # revision. Existing development tables may have been created earlier.
    op.execute("ALTER TABLE transfer_quotes ADD COLUMN IF NOT EXISTS "
               "otp_last_sent_at TIMESTAMP WITH TIME ZONE")


def downgrade():
    raise RuntimeError("Automatic downgrade disabled to preserve OTP resend metadata")
