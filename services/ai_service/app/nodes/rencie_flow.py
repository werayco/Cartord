import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from urllib.parse import urlencode
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_groq import ChatGroq
from langgraph.config import get_stream_writer
from langgraph.graph import END
from langgraph.types import Command, interrupt

from app.core.config import settings
from app.core.schemas import TransferSlots
from app.services.agent_state import AgentState
from app.services.agent_tools import call_service
from app.services.outbox import enqueue_ai_event
from app.services.llm_observability import ainvoke_with_metrics


CANCEL_WORDS = {
    "cancel",
    "stop",
    "never mind",
    "nevermind",
    "no thanks",
    "okay never mind",
    "ok never mind",
    "alright never mind",
    "okay cancel",
    "ok cancel",
    "alright cancel",
}

CONFIRM_WORDS = {
    "yes",
    "y",
    "confirm",
    "yeah",
    "yep",
    "sure",
    "go ahead",
    "do it",
}

MAX_NAME_ATTEMPTS = 3
MAX_OTP_ATTEMPTS = 3
MAX_TRANSFER_AMOUNT = Decimal("5000000")

slot_llm = ChatGroq(
    model="openai/gpt-oss-safeguard-20b",
    api_key=settings.LLM_API_KEY,
    temperature=0,
    max_tokens=512,
).with_structured_output(TransferSlots, method="json_mode")


def mask_email(email: str) -> str:
    try:
        local, domain = email.split("@", 1)
        return f"{local[:1]}***@{domain[:1]}***{domain[domain.rfind('.') :]}"

    except ValueError:
        return "***"


def parse_amount(value: str) -> Decimal | None:
    cleaned = re.sub(r"[^\d.]", "", value.replace(",", ""))

    if not cleaned or cleaned.count(".") > 1:
        return None

    try:
        amount = Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None

    if amount <= 0:
        return None

    return amount


def is_cancel(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9\s]", "", value.lower())
    normalized = " ".join(normalized.split())

    if normalized in CANCEL_WORDS:
        return True

    return normalized.startswith(("okay ", "ok ", "alright ")) and normalized.split(
        " ", 1
    )[1] in {
        "cancel",
        "stop",
        "never mind",
        "nevermind",
        "no thanks",
    }


def response_dict(result: Any) -> dict:
    if isinstance(result, dict) and isinstance(result.get("response"), dict):
        return result["response"]

    return result if isinstance(result, dict) else {}


def response_list(result: Any) -> list[dict]:
    if isinstance(result, list):
        return result

    if isinstance(result, dict):
        return result.get("response") or result.get("users") or []

    return []


def error_code(result: Any) -> str:
    if not isinstance(result, dict):
        return ""

    detail = result.get("detail")

    if isinstance(detail, dict):
        return str(detail.get("code", ""))

    return str(result.get("code", ""))


def cancelled(
    message: str = "No problem, I've cancelled that transfer. No money was moved.",
) -> Command:
    return Command(
        goto=END,
        update={
            "transfer_draft": {},
            "messages": [AIMessage(content=message)],
        },
    )


def recipient_choices(users: list[dict]) -> dict:
    return {
        "kind": "recipient_choices",
        "options": [
            {
                "index": index,
                "name": user.get("full_name") or user.get("name", ""),
                "email": mask_email(user.get("email", "")),
            }
            for index, user in enumerate(users, 1)
        ],
    }


async def collect_transfer_details(
    state: AgentState,
    config: RunnableConfig,
) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "collect_transfer_details",
            "message": "Checking the recipient and transfer amount...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})

    if draft.get("recipient_query") and not draft.get("recipient"):
        return Command(
            goto="validate_recipient",
            update={"transfer_draft": draft},
        )

    if draft.get("recipient") and draft.get("amount"):
        return Command(
            goto="check_transfer_wallet",
            update={"transfer_draft": draft},
        )

    missing = []

    if not draft.get("recipient") and not draft.get("recipient_query"):
        missing.append("who you would like to send money to")

    if not draft.get("amount"):
        missing.append("how much you would like to send")

    answer = interrupt(
        {"question": (f"Sure, could you tell me {' and '.join(missing)}?")}
    )

    text = str(answer).strip()

    if is_cancel(text):
        return cancelled()

    if draft.get("name_attempts"):
        return Command(
            goto="general_agent",
            update={
                "transfer_draft": {},
                "intent": "general",
            },
        )

    if (
        not draft.get("recipient")
        and not draft.get("recipient_query")
        and not re.search(r"\d", text)
    ):
        draft["recipient_query"] = text

    else:
        slots: TransferSlots = await ainvoke_with_metrics(
            slot_llm,
            [
                SystemMessage(
                    content=(
                        "Extract transfer details as JSON. "
                        "Return recipient_name and amount. "
                        "Use null for missing values."
                    )
                ),
                HumanMessage(content=text),
            ],
            "slot",
            config,
        )

        if slots.recipient_name:
            draft["recipient_query"] = slots.recipient_name

        if slots.amount:
            draft["amount"] = str(slots.amount)

        elif not draft.get("amount") and parse_amount(text):
            draft["amount"] = text

    return Command(
        goto="collect_transfer_details",
        update={"transfer_draft": draft},
    )


async def validate_recipient(state: AgentState) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "validate_recipient",
            "message": "Looking up the recipient...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})
    query = str(draft.get("recipient_query", "")).strip()

    attempts = int(draft.get("name_attempts", 0)) + 1

    url = (
        f"{settings.AUTH_BASE_URL}/api/v1/auth/buyer/search?"
        f"{urlencode({'name': query, 'limit': 5})}"
    )

    result = await call_service(
        "GET",
        url,
        state["user_id"],
        "users:read",
    )

    users = [
        user
        for user in response_list(result)
        if str(user.get("id")) != str(state["user_id"])
    ]

    if not users:
        if attempts >= MAX_NAME_ATTEMPTS:
            return cancelled(
                "I couldn't find that person after a few tries, "
                "so I've stopped the transfer."
            )

        draft.pop("recipient_query", None)
        draft["name_attempts"] = attempts

        return Command(
            goto="collect_transfer_details",
            update={
                "transfer_draft": draft,
                "messages": [
                    AIMessage(
                        content=(
                            f'I couldn\'t find anyone named "{query}". '
                            "Please check the spelling and try again."
                        )
                    )
                ],
            },
        )

    draft["candidates"] = users
    draft["name_attempts"] = attempts

    return Command(
        goto="confirm_recipient",
        update={"transfer_draft": draft},
    )


async def confirm_recipient(state: AgentState) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "confirm_recipient",
            "message": "Preparing the recipient details for confirmation...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})
    candidates = draft.get("candidates") or []

    answer = interrupt(
        {
            "question": (
                "Please confirm the recipient, or choose the matching person by number."
            ),
            "cards": [
                recipient_choices(candidates),
                {
                    "kind": "yes_no",
                    "yes": "Yes",
                    "no": "No",
                },
            ],
        }
    )

    reply = str(answer).strip().lower()

    if is_cancel(reply):
        return cancelled()

    selected = None

    if len(candidates) == 1 and reply in CONFIRM_WORDS:
        selected = candidates[0]

    elif reply.isdecimal():
        index = int(reply) - 1

        if 0 <= index < len(candidates):
            selected = candidates[index]

    if not selected:
        draft.pop("candidates", None)
        draft.pop("recipient_query", None)

        return Command(
            goto="collect_transfer_details",
            update={
                "transfer_draft": draft,
                "messages": [
                    AIMessage(content="Okay, let's try the recipient name again.")
                ],
            },
        )

    draft.pop("candidates", None)

    draft["recipient"] = {
        "id": str(selected["id"]),
        "full_name": selected.get("full_name") or selected.get("name", ""),
        "email_masked": mask_email(selected.get("email", "")),
    }

    return Command(
        goto="collect_transfer_details",
        update={"transfer_draft": draft},
    )


async def check_transfer_wallet(state: AgentState) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "check_transfer_wallet",
            "message": "Checking the transfer amount and wallet requirements...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})
    amount = parse_amount(str(draft.get("amount", "")))

    if amount is None:
        draft.pop("amount", None)

        return Command(
            goto="collect_transfer_details",
            update={
                "transfer_draft": draft,
                "messages": [
                    AIMessage(
                        content=(
                            "That amount is invalid. Please enter a positive amount."
                        )
                    )
                ],
            },
        )

    if amount > MAX_TRANSFER_AMOUNT:
        return cancelled(f"The maximum transfer amount is {MAX_TRANSFER_AMOUNT:,.2f}.")

    draft["amount"] = str(amount)
    draft.setdefault("idempotency_key", str(uuid4()))

    return Command(
        goto="request_transfer_otp",
        update={"transfer_draft": draft},
    )


async def request_transfer_otp(state: AgentState) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "request_transfer_otp",
            "message": "Creating the secure transfer request and sending your OTP...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})

    transfer_id = draft.setdefault("transfer_id", str(uuid4()))
    await enqueue_ai_event(
        "transfer.initiate.requested",
        state,
        {
            "transfer_id": transfer_id,
            "idempotency_key": draft["idempotency_key"],
            "sender_id": str(state["user_id"]),
            "recipient_id": draft["recipient"]["id"],
            "amount": draft["amount"],
        },
    )
    draft["otp_attempts"] = 0

    return Command(
        goto="confirm_transfer",
        update={"transfer_draft": draft},
    )


async def confirm_transfer(state: AgentState) -> Command:
    writer = get_stream_writer()
    writer(
        {
            "type": "thought",
            "node": "confirm_transfer",
            "message": "Waiting for your OTP to authorize the transfer...",
        }
    )
    draft = dict(state.get("transfer_draft") or {})

    answer = interrupt(
        {
            "question": (
                f"Please confirm sending "
                f"{Decimal(draft['amount']):,.2f} to "
                f"{draft['recipient']['full_name']}. "
                "I've sent an OTP to your email. "
                "Enter the OTP here, or type cancel or resend."
            ),
            "cards": [
                {
                    "kind": "transfer_summary",
                    "recipient": draft["recipient"]["full_name"],
                    "recipient_email": draft["recipient"]["email_masked"],
                    "amount": f"{Decimal(draft['amount']):,.2f}",
                }
            ],
        }
    )

    otp = str(answer).strip()
    transfer_url = f"{settings.PAYMENT_BASE_URL}/transfers/{draft['transfer_id']}"

    if is_cancel(otp):
        await enqueue_ai_event(
            "transfer.cancel.requested",
            state,
            {"transfer_id": draft["transfer_id"], "sender_id": str(state["user_id"])},
        )

        return cancelled()

    if otp.lower() == "resend":
        await enqueue_ai_event(
            "transfer.otp.resend.requested",
            state,
            {"transfer_id": draft["transfer_id"], "sender_id": str(state["user_id"])},
        )
        message = "I've requested a new OTP to be sent to your email."
        return Command(
            goto="confirm_transfer",
            update={
                "transfer_draft": draft,
                "messages": [AIMessage(content=message)],
            },
        )

    if not re.fullmatch(r"\d{4,8}", otp):
        return Command(
            goto="confirm_transfer",
            update={
                "transfer_draft": draft,
                "messages": [
                    AIMessage(
                        content=("Please enter only the digits from the OTP email.")
                    )
                ],
            },
        )

    await enqueue_ai_event(
        "transfer.confirm.requested",
        state,
        {
            "transfer_id": draft["transfer_id"],
            "sender_id": str(state["user_id"]),
            "otp": otp,
        },
    )
    writer(
        {
            "type": "thought",
            "node": "confirm_transfer",
            "message": "Your OTP was submitted. The payment service is processing the transfer securely...",
        }
    )
    return Command(
        goto=END,
        update={
            "transfer_draft": {},
            "messages": [
                AIMessage(
                    content="Your OTP has been submitted. The payment service is processing the transfer atomically. You will receive the result shortly."
                )
            ],
        },
    )


async def rencie_flow(
    state: AgentState,
    config: RunnableConfig,
) -> Command:
    return await collect_transfer_details(state, config)
