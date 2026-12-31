from datetime import datetime
from uuid import UUID
from sqlalchemy import DateTime, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class InventoryFinalization(Base):
    __tablename__ = "inventory_finalizations"
    order_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    operation_id: Mapped[UUID] = mapped_column(Uuid, unique=True)
    action: Mapped[str] = mapped_column(String(16))
    items: Mapped[list] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(24))
    error: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
