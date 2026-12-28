from typing import Annotated

from uuid import UUID


from langchain_core.messages import BaseMessage

from langgraph.graph.message import add_messages

from typing_extensions import NotRequired, TypedDict


class OrderDraft(TypedDict, total=False):
    product_query: str

    product_name: str

    search_matches: list[dict]

    sku: str

    quantity: int

    price: float

    total: float

    delivery_address_id: str


class TransferDraft(TypedDict, total=False):
    recipient_query: str

    recipient: dict

    candidates: list[dict]

    amount: str

    idempotency_key: str

    transfer_id: str

    otp_attempts: int

    name_attempts: int


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

    user_id: UUID

    user_email: str

    users_name: str

    conversation_id: NotRequired[UUID]

    intent: NotRequired[str]

    order_detail_id: NotRequired[str | None]

    order_draft: NotRequired[OrderDraft]

    transfer_draft: NotRequired[TransferDraft]

    conversation_id: NotRequired[UUID]
