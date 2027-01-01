from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class PreferenceColumns:
    preferred_name: Mapped[str] = mapped_column(String(80), default="", server_default="")
    country: Mapped[str] = mapped_column(String(80), default="", server_default="")
    currency: Mapped[str] = mapped_column(String(3), default="", server_default="")
    preferences: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    onboarding_status: Mapped[str] = mapped_column(String(20), default="not_started", server_default="not_started")
    current_step: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    schema_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserPreferences(PreferenceColumns, Base):
    __tablename__ = "user_preferences"
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("buyer.id", ondelete="CASCADE"), primary_key=True)


class SellerPreferences(PreferenceColumns, Base):
    __tablename__ = "seller_preferences"
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("seller.id", ondelete="CASCADE"), primary_key=True)
