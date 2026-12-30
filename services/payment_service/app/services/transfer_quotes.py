from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID, uuid4
import hashlib
import secrets
from fastapi import HTTPException
from typing import Literal
from sqlalchemy import select, or_
from app.core.config import settings
from app.core.schemas import StartTransfer
from app.models import Transfer, UserWallet
from app.models.exchange_rate import ExchangeRate
from app.models.transfer_quote import TransferQuote
from app.services.exchange_rates import snapshot
from app.controllers.transfer_controller import buyer, response, owned, emit


class QuoteRequest(StartTransfer):
    currency: Literal["NGN", "USD"] = "NGN"


def quote_amount(amount, currency, info, now):
    rate, expires = Decimal("1"), now + timedelta(minutes=5)
    if currency == "USD":
        if not info["available"]:
            raise HTTPException(503, "USD rate unavailable or stale. Try again later or choose NGN in your preferences.")
        rate = Decimal(info["rate"])
        expires = min(expires, datetime.fromisoformat(info["expires_at"]))
    ngn = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if not Decimal("0.01") <= ngn <= Decimal("1000000"):
        raise HTTPException(422, "The NGN equivalent must be between 0.01 and 1,000,000 NGN")
    if expires <= now:
        raise HTTPException(503, "Rate expired. Please request a new quote.")
    return rate, ngn, expires


def review_response(transfer, quote):
    return {**response(transfer), "quote_id": str(quote.id), "amount": str(quote.input_amount),
            "currency": quote.input_currency, "amount_ngn": str(quote.amount_ngn),
            "rate": str(quote.rate), "expires_at": quote.expires_at.isoformat()}


async def create_transfer_with_quote(body, user, db):
    buyer(user)
    if not user.get("email"):
        raise HTTPException(400, "An email address is required")
    sender_id = UUID(str(user["id"]))
    if sender_id == body.recipient_id:
        raise HTTPException(400, "Choose another recipient")
    async with db.begin():
        # Serialize idempotent creation per sender. No funds move at review.
        sender = (await db.execute(select(UserWallet).where(
            UserWallet.customer_id == sender_id).with_for_update())).scalar_one_or_none()
        if sender is None:
            raise HTTPException(404, "Sender wallet not found")
        existing = (await db.execute(select(Transfer).where(
            Transfer.idempotency_key == str(body.idempotency_key)))).scalar_one_or_none()
        if existing is not None:
            quote = (await db.execute(select(TransferQuote).where(
                TransferQuote.transfer_id == existing.id))).scalar_one_or_none()
            if (quote is None or existing.sender_id != sender_id or existing.recipient_id != body.recipient_id
                    or quote.input_amount != body.amount or quote.input_currency != body.currency
                    or existing.conversation_id != (str(body.conversation_id) if body.conversation_id else None)):
                raise HTTPException(409, "Idempotency key already used for another transfer")
            return review_response(existing, quote)
        recipient = (await db.execute(select(UserWallet).where(
            UserWallet.customer_id == body.recipient_id))).scalar_one_or_none()
        if recipient is None:
            raise HTTPException(404, "Recipient wallet not found")
        now = datetime.now(timezone.utc)
        rate_row = await db.get(ExchangeRate, ("USD", "NGN")) if body.currency == "USD" else None
        rate, ngn, expires = quote_amount(body.amount, body.currency,
            snapshot(rate_row, now, settings.EXCHANGE_RATE_MAX_AGE_HOURS), now)
        transfer = Transfer(id=uuid4(), sender_id=sender_id, recipient_id=body.recipient_id,
            recipient_name=body.recipient_name, amount=ngn, status="awaiting_confirmation",
            idempotency_key=str(body.idempotency_key), otp_attempts=0, otp_hash=None, otp_expires_at=None,
            conversation_id=str(body.conversation_id) if body.conversation_id else None)
        quote = TransferQuote(id=uuid4(), sender_id=sender_id, recipient_id=body.recipient_id,
            recipient_name=body.recipient_name, input_amount=body.amount, input_currency=body.currency,
            rate=rate, amount_ngn=ngn, created_at=now, expires_at=expires, transfer_id=transfer.id)
        db.add(transfer)
        db.add(quote)
        await db.flush()
        result = review_response(transfer, quote)
    return result


async def confirm_transfer(transfer_id, user, db):
    buyer(user)
    if not user.get("email"):
        raise HTTPException(400, "An email address is required")
    async with db.begin():
        transfer = await owned(db, transfer_id, user)
        # Retries cannot create another OTP or transfer.
        if transfer.status != "awaiting_confirmation":
            return response(transfer)
        quote = (await db.execute(select(TransferQuote).where(
            TransferQuote.transfer_id == transfer.id).with_for_update())).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if quote is None or quote.expires_at <= now:
            raise HTTPException(409, "Quote expired. Review a new transfer before confirming.")
        if quote.sender_id != transfer.sender_id or quote.recipient_id != transfer.recipient_id or quote.amount_ngn != transfer.amount:
            raise HTTPException(409, "Transfer quote does not match the pending transfer")
        await db.execute(select(UserWallet).where(UserWallet.customer_id == transfer.sender_id).with_for_update())
        recent = (await db.execute(select(Transfer.id).outerjoin(TransferQuote, TransferQuote.transfer_id == Transfer.id).where(
            Transfer.sender_id == transfer.sender_id, Transfer.id != transfer.id,
            Transfer.status != "awaiting_confirmation",
            or_(Transfer.created_at > now - timedelta(seconds=60),
                TransferQuote.otp_last_sent_at > now - timedelta(seconds=60))).limit(1))).first()
        if recent:
            raise HTTPException(429, "Please wait a minute before requesting another code")
        otp = f"{secrets.randbelow(1000000):06d}"
        transfer.status = "awaiting_otp"
        transfer.otp_hash = hashlib.sha256(otp.encode()).hexdigest()
        transfer.otp_expires_at = quote.expires_at
        quote.otp_last_sent_at = now
        emit(db, transfer, "transfer.otp.requested", user_email=user["email"], otp=otp)
        await db.flush()
        result = response(transfer)
    return result
