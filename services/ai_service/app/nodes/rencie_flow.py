import re
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.graph import END
from langgraph.types import Command, interrupt

from app.core.config import settings
from app.core.schemas import TransferSlots
from app.core.utils import (
    guard_interrupt_reply,
    cancelled,
    extract_transfer_otp,
    is_cancel,
    mask_email,
    payment_transfer,
    response_list,
)
from app.services.agent_state import AgentState
from app.services.agent_tools import call_service
from app.services.llm_factory import get_chat_model
from app.services.llm_observability import ainvoke_with_metrics
from app.services.wallet_display import preferred_currency


MAX_NAME_ATTEMPTS = 3
MAX_OTP_ATTEMPTS = 3
MAX_TRANSFER_AMOUNT = Decimal("1000000")

slot_llm = get_chat_model(
    "slot",
    temperature=0,
    max_tokens=512,
).with_structured_output(TransferSlots, method="json_mode")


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
    if draft.get("currency") not in {"NGN", "USD"}:
        draft["currency"] = await preferred_currency(state["user_id"], call_service)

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
        missing.append(f"how much you would like to send in {draft['currency']}")
    prompt = draft.pop("prompt", None) or (
        f"Sure, could you tell me {' and '.join(missing)}?"
    )

    answer = interrupt({"question": prompt})

    stopped = await guard_interrupt_reply(answer, prompt, config)
    if stopped:
        return stopped

    text = str(answer).strip()

    if is_cancel(text):
        return cancelled()

    if (
        not draft.get("recipient")
        and not draft.get("recipient_query")
        and re.fullmatch(r"[A-Za-z][A-Za-z'-]{1,30}", text)
        and text.lower() not in {"wait", "hold", "hi", "hello", "hey", "ok", "okay", "yes", "no"}
    ):
        draft["recipient_query"] = text

    else:
        slots: TransferSlots = await ainvoke_with_metrics(
            slot_llm,
            [
                SystemMessage(
                    content=(
                        "Extract transfer details as JSON. "
                        "Return recipient_name, amount as an exact decimal string, and explicitly stated currency (NGN or USD, null if omitted). "
                        "Tolerate minor typos in phrases like 'send money to <name>' "
                        "(for example, 'totolani' means 'tolani'). "
                        "Use null for missing values or non-transfer messages like 'wait'."
                    )
                ),
                HumanMessage(content=text),
            ],
            "slot",
            config,
        )

        if slots.recipient_name:
            draft["recipient_query"] = slots.recipient_name
        if slots.currency:
            draft["currency"] = slots.currency

        if slots.amount is not None:
            draft["amount"] = str(slots.amount)

        if not slots.recipient_name and slots.amount is None and not slots.currency:
            return Command(goto="collect_transfer_details", update={
                "transfer_draft": {**draft, "prompt": "Please provide the recipient or transfer amount requested."},
            })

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

    auth_base = settings.AUTH_BASE_URL.rstrip("/")
    if not auth_base.endswith("/api/v1"):
        auth_base += "/api/v1"
    result = await call_service("GET", auth_base + "/auth/buyer/recipients",
                                state["user_id"], "users:read", params={"query": query})

    if result.get("error"):
        return cancelled("Recipient lookup is unavailable. Please try again shortly.")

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
        draft["prompt"] = (
            f'I couldn\'t find anyone named "{query}". '
            "Please check the spelling and try again."
        )

        return Command(
            goto="collect_transfer_details",
            update={"transfer_draft": draft},
        )

    if len(users) > 1:
        draft.pop("recipient_query", None)
        draft["prompt"] = "More than one person has that name. Please enter their exact username or email."
        return Command(goto="collect_transfer_details", update={"transfer_draft": draft})
    selected = users[0]
    draft["name_attempts"] = attempts
    draft["recipient"] = {
        "id": str(selected["id"]),
        "full_name": selected.get("full_name") or selected.get("name", ""),
        "email_masked": mask_email(selected.get("email", "")),
    }

    return Command(goto="collect_transfer_details", update={"transfer_draft": draft})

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
    try:
        amount = Decimal(str(draft.get("amount", "")))
        if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.01")):
            amount = None
    except InvalidOperation:
        amount = None

    if amount is None:
        draft.pop("amount", None)
        draft["prompt"] = "Enter a positive amount with at most two decimal places."

        return Command(
            goto="collect_transfer_details",
            update={"transfer_draft": draft},
        )

    if draft.get("currency") not in {"NGN", "USD"}:
        draft["currency"] = await preferred_currency(state["user_id"], call_service)
    if draft["currency"] == "NGN" and amount > MAX_TRANSFER_AMOUNT:
        return cancelled(f"The maximum transfer amount is NGN {MAX_TRANSFER_AMOUNT:,.2f}.")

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

    draft.setdefault("idempotency_key", str(uuid4()))
    if draft.get("currency") not in {"NGN", "USD"}:
        draft["currency"] = await preferred_currency(state["user_id"], call_service)
    result = await payment_transfer(state, "POST", payload={
        "recipient_id": draft["recipient"]["id"], "amount": draft["amount"],
        "currency": draft["currency"],
        "recipient_name": draft["recipient"].get("full_name") or draft["recipient"].get("name"),
        "idempotency_key": draft["idempotency_key"],
        "conversation_id": str(state["conversation_id"]),
    })

    if not result.get("error") and draft["currency"] == "USD" and not result.get("amount_ngn"):
        return Command(goto=END, update={"transfer_draft": draft, "messages": [AIMessage(
            content="I couldn't verify the NGN debit for this USD transfer. Please check the transfer status before retrying.")]})
    if not result.get("error"):
        draft["amount_ngn"] = str(result.get("amount_ngn") or result.get("amount") or draft["amount"])
        if result.get("currency") in {"NGN", "USD"}:
            draft["currency"] = result["currency"]
            draft["amount"] = str(result["amount"])
    if not result.get("error") and result.get("status") == "awaiting_confirmation":
        result = await payment_transfer(state, "POST", f"/{result['id']}/confirm")

    if result.get("error"):
        return Command(goto=END, update={"transfer_draft": draft, "messages": [AIMessage(
            content="I couldn't confirm the transfer request. Please try again; I'll keep the same request reference.")]})

    draft["transfer_id"] = result["id"]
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
                f"{draft.get('currency', 'NGN')} {Decimal(draft['amount']):,.2f} to "
                f"{draft['recipient']['full_name']}. "
                "I've sent an OTP to your email. "
                f"Your wallet debit is NGN {Decimal(draft.get('amount_ngn', draft['amount'])):,.2f}. Enter the OTP here, or type cancel or resend."
            ),
            "cards": [
                {
                    "kind": "transfer_summary",
                    "recipient": draft["recipient"]["full_name"],
                    "recipient_email": draft["recipient"]["email_masked"],
                    "amount": f"{draft.get('currency', 'NGN')} {Decimal(draft['amount']):,.2f}",
                },
                {"kind": "otp_actions", "actions": [
                    {"label": "Cancel", "value": "cancel"},
                    {"label": "Resend OTP", "value": "resend"},
                ]},
            ],
        }
    )
    stopped = await guard_interrupt_reply(answer, "A six-digit transfer OTP, or cancel/resend", kind="otp")
    if stopped:
        return stopped
    otp = str(answer).strip()
    path = f"/{draft['transfer_id']}"
    if is_cancel(otp):
        result = await payment_transfer(state, "POST", path + "/cancel")
        if result.get("error"):
            return cancelled("I couldn't confirm cancellation. Check the transfer status before starting another transfer.")
        return cancelled()

    if otp.lower() == "resend":
        result = await payment_transfer(state, "POST", path + "/resend-otp")
        message = ("I couldn't resend the OTP yet. Wait a minute and try again."
                   if result.get("error") else "I've queued a new OTP email.")
        return Command(goto="confirm_transfer", update={"transfer_draft": draft,
                       "messages": [AIMessage(content=message)]})

    otp = extract_transfer_otp(otp)
    if otp is None:
        return Command(goto="confirm_transfer", update={"transfer_draft": draft,
                       "messages": [AIMessage(content="Enter the six-digit OTP, or type cancel or resend.")]})

    result = await payment_transfer(state, "POST", path + "/verify-otp", {"otp": otp})
    if result.get("error"):
        if result.get("status") in (400, 429):
            draft["otp_attempts"] = int(draft.get("otp_attempts", 0)) + 1
            if draft["otp_attempts"] >= MAX_OTP_ATTEMPTS:
                await payment_transfer(state, "POST", path + "/cancel")
                return cancelled("The OTP could not be verified. Please check the transfer status before trying again.")
            message = "The OTP could not be verified. Check the code, or type resend or cancel."
        else:
            message = "I couldn't confirm verification. You can retry the same code; do not start another transfer."
        return Command(goto="confirm_transfer", update={"transfer_draft": draft,
                       "messages": [AIMessage(content=message)]})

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
