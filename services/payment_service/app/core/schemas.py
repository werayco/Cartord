import uuid
from typing import Annotated

from enum import Enum


from pydantic import BaseModel
from pydantic import ConfigDict, Field, StringConstraints
from decimal import Decimal


class WalletCreate(BaseModel):
    customer_id: uuid.UUID


class PaymentStatus(Enum):
    FAILED = "FAILED"

    SUCCEEDED = "SUCCESS"

    PENDING = "PENDING"


class Roles(Enum):
    BUYER = "buyer"

    SELLER = "seller"


class WalletResponse(BaseModel):
    initial_amount: Decimal

    current_balance: Decimal


class WalletDisplay(BaseModel):
    amount: Decimal
    currency: str
    approximate: bool
    rate: Decimal | None = None
    source_updated_at: str | None = None
    expires_at: str | None = None


class BuyerWalletResponse(WalletResponse):
    currency: str = "NGN"
    display: WalletDisplay


class StartTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_id: uuid.UUID
    recipient_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = None
    idempotency_key: uuid.UUID
    amount: Decimal = Field(gt=0, le=1000000, max_digits=18, decimal_places=2)
    conversation_id: uuid.UUID | None = None


class VerifyOTP(BaseModel):
    model_config = ConfigDict(extra="forbid")
    otp: str = Field(pattern=r"^[0-9]{6}$")
