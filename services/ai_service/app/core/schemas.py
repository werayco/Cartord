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

    amount: int | None = Field(
        default=None,
        description=(
            "The transfer amount as an integer only, with no currency symbol, words, "
            "commas, or decimal places when the intent is 'transfer_money'. "
            "For example, return 100 for 'N100', "
            "'₦100', or '100 naira'. "
            "Return null when no amount is provided."
        ),
    )

class OrderSlots(BaseModel):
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

    amount: int | None = Field(
        default=None,
        description=(
            "Transfer amount as an integer only, without currency symbols or words. "
            "For example, return 100 for 'N100', '₦100', or '100 naira'."
        ),
    )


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
