from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from enum import Enum
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field

class AIRequest(BaseModel):
    query: str


class InterruptReplyRelevance(BaseModel):
    related: bool = Field(description="Whether the reply addresses the specific input requested, including invalid attempts or clarification about that input.")


class Conversation(BaseModel):
    user_id: UUID


class Roles(Enum):
    ADMIN = "admin"

    SELLER = "seller"


class IntentClassification(BaseModel):
    intent: Literal["place_order", "check_balance", "transfer_money", "order_detail", "payment_detail", "transfer_detail", "transfer_history", "policy_question", "general"] = (
        Field(
            description="The single best-matching intent for the customer's latest message."
        )
    )

    order_id: str | None = Field(
        default=None,
        description="Full order UUID explicitly supplied by the customer for order_detail; otherwise null. Never invent it.",
    )

    product_query: str | None = Field(
        default=None,
        description="Product name the customer explicitly mentioned when the intent is 'place_order', if any.",
    )

    quantity: int | None = Field(
        default=None, description="Quantity the customer explicitly mentioned when the intent is 'place_order', if any."
    )

    recipient_name: str | None = Field(
        default=None,
        description=(
            "The name of the person the customer explicitly wants to send money to, when the intent is 'transfer_money'. "
            "Extract it from "
            "phrases such as 'send it to xxx'."
        ),
    )

    currency: Literal["NGN", "USD"] = Field(default="NGN", description="Explicit currency: NGN for naira, USD for US dollars. Use NGN as a placeholder when omitted; application code resolves the preference.")
    currency_explicit: bool = Field(default=False, description="True only when the latest message explicitly specifies NGN/naira or USD/US dollars. Never infer this from conversation history.")
    amount: Decimal | None = Field(default=None, description="Transfer amount as an exact decimal string without currency symbols, for example '0.50'. Null when omitted.")


class OrderSlots(BaseModel):
    currency: Literal["NGN", "USD"] | None = Field(default=None, description="Explicit display currency in this reply; null when omitted.")
    product_query: str | None = Field(
        default=None, description="Product name or SKU, if mentioned."
    )

    quantity: int | None = Field(
        default=None, description="Quantity (it is an integer), if mentioned."
    )


class TransferSlots(BaseModel):
    recipient_name: str | None = Field(
        default=None,
        description=(
            "Recipient name or account identifier explicitly provided by the user."
        ),
    )

    currency: Literal["NGN", "USD"] | None = Field(default=None, description="Explicit NGN/naira or USD/US dollars in this reply; null when omitted.")
    amount: Decimal | None = Field(default=None, description="Exact transfer amount as a decimal string, for example '0.50'; null when omitted.")


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:

        v = " ".join(v.split())

        if not v:
            raise ValueError("title cannot be blank")

        return v


class AIMessageFeedbackCreate(BaseModel):
    feedback: Literal["good", "bad"]
