from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4
from sqlalchemy import DateTime, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class Transfer(Base):
    __tablename__ = "wallet_transfers"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    sender_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), index=True)
    recipient_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), index=True)
    recipient_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    otp_hash: Mapped[str | None] = mapped_column(Text)
    otp_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    conversation_id: Mapped[str | None] = mapped_column(Text)
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
