import uuid
from datetime import datetime
from sqlalchemy import DateTime, Numeric, func
from decimal import Decimal
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class UserWallet(Base):
    __tablename__ = "user_wallet"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    customer_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False, unique=True, index=True
    )

    initial_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=100000
    )

    current_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=100000
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=func.now(), onupdate=func.now()
    )
