from __future__ import annotations
from datetime import datetime
from typing import Optional
from uuid import UUID
from sqlalchemy import Boolean, DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7
from app.db.session import Base


class Buyer(Base):
    __tablename__ = "buyer"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid7)

    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)

    name: Mapped[str] = mapped_column(String, nullable=False)

    username: Mapped[str] = mapped_column(
        String, unique=True, nullable=False, index=True
    )

    password: Mapped[str] = mapped_column(String, nullable=False)

    shipping_address: Mapped[str] = mapped_column(String, nullable=False)

    phone_number: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    profile_picture_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
