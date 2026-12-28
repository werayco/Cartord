from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo


def transfer_status_text(details: dict) -> str:
    status = str(details.get("status") or "Unavailable").replace("_", " ").capitalize()
    name = details.get("recipient_name") or "Unavailable"
    reference = details.get("id") or "Unavailable"
    try:
        amount = Decimal(str(details.get("amount")))
        amount_text = f"₦{amount:,.2f}" if amount.is_finite() else "Unavailable"
    except InvalidOperation:
        amount_text = "Unavailable"
    try:
        created = datetime.fromisoformat(str(details.get("created_at")).replace("Z", "+00:00"))
        if created.tzinfo is None:
            raise ValueError("Missing time zone")
        created_text = created.astimezone(ZoneInfo("Africa/Lagos")).strftime("%d %b %Y, %I:%M:%S %p WAT")
    except ValueError:
        created_text = "Unavailable"
    return (
        f"Transfer status: **{status}**\n\n"
        f"Recipient: {name}\n\n"
        f"Created: {created_text}\n\n"
        f"Amount: {amount_text}\n\n"
        f"Reference: {reference}"
    )
