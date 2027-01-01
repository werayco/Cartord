import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from app.core.schemas import StartTransfer, VerifyOTP
from app.models import Transfer, UserWallet, OutboxEvent


def buyer(user):
    if user.get("role") != "buyer":
        raise HTTPException(403, "Only buyers can transfer money")
    if user.get("act") and "transfers:write" not in user.get("scope", "").split():
        raise HTTPException(403, "Transfer permission required")


def response(row):
    return {"id": str(row.id), "status": row.status}


def emit(db, row, kind, **payload):
    db.add(OutboxEvent(event_type=kind, aggregate_id=str(row.id), payload={
        "transfer_id": str(row.id), "sender_id": str(row.sender_id),
        "conversation_id": row.conversation_id, **payload,
    }))


async def owned(db, transfer_id, user):
    buyer(user)
    row = (await db.execute(select(Transfer).where(
        Transfer.id == transfer_id, Transfer.sender_id == UUID(str(user["id"]))
    ).with_for_update())).scalar_one_or_none()
    if not row:
        raise HTTPException(404, "Transfer not found")
    return row

class TransferController:
    @staticmethod
    async def start_transfer(body, user, db):
        buyer(user)
        if not user.get("email"):
            raise HTTPException(400, "An email address is required")
        return await TransferController._create(body, user, db)

    @staticmethod
    async def _create(body, user, db, legacy_event=None):
        sender_id = UUID(str(user["id"]))
        if sender_id == body.recipient_id:
            raise HTTPException(400, "Choose another recipient")

        sender = (await db.execute(select(UserWallet).where(
            UserWallet.customer_id == sender_id).with_for_update())).scalar_one_or_none()
        
        if not sender:
            raise HTTPException(404, "Sender wallet not found")
        
        existing = (await db.execute(select(Transfer).where(
            Transfer.idempotency_key == str(body.idempotency_key)))).scalar_one_or_none()
        
        if existing:
            if (existing.sender_id != sender_id or existing.recipient_id != body.recipient_id
                    or existing.amount != body.amount
                    or (legacy_event and str(existing.id) != str(legacy_event["transfer_id"]))):
                raise HTTPException(409, "Idempotency key already used for another transfer")
            return response(existing)
        
        if not (await db.execute(select(UserWallet).where(
                UserWallet.customer_id == body.recipient_id))).scalar_one_or_none():
            
            raise HTTPException(404, "Recipient wallet not found")
        now = datetime.now(timezone.utc)
        recent = (await db.execute(select(Transfer.id).where(
            Transfer.sender_id == sender_id, Transfer.status != "awaiting_confirmation", Transfer.created_at > now - timedelta(seconds=60)
        ).limit(1))).first()

        if recent:
            raise HTTPException(429, "Please wait a minute before requesting another code")
        
        otp = legacy_event["otp"] if legacy_event else f"{secrets.randbelow(1000000):06d}"

        row = Transfer(id=UUID(str(legacy_event["transfer_id"])) if legacy_event else uuid4(),
            idempotency_key=str(body.idempotency_key),
            sender_id=sender_id,
            recipient_id=body.recipient_id,
            recipient_name=body.recipient_name,
            amount=body.amount,
            status="awaiting_otp",
            otp_hash=hashlib.sha256(otp.encode()).hexdigest(),
            otp_attempts=0,
            otp_expires_at=now + timedelta(minutes=10),
            conversation_id=str(body.conversation_id) if body.conversation_id else None)
        
        db.add(row)
        if not legacy_event:
            emit(db, row, "transfer.otp.requested", user_email=user["email"], otp=otp)

        await db.commit()
        return response(row)

    @staticmethod
    async def verify_transfer_otp(transfer_id, body, user, db):
        row = await owned(db, transfer_id, user)
        if row.status in ("processing", "completed"):
            return response(row)
        
        if row.status not in ("awaiting_otp", "pending") or row.otp_attempts >= 5:
            raise HTTPException(400, "Transfer can no longer be authorized")
        if not row.otp_expires_at or row.otp_expires_at <= datetime.now(timezone.utc):
            row.status = "failed"
            emit(db, row, "transfer.failed", reason="OTP expired. No money was moved.")
            await db.commit()
            raise HTTPException(400, "OTP expired; start again")
        
        if not secrets.compare_digest(hashlib.sha256(body.otp.encode()).hexdigest(), row.otp_hash or ""):
            row.otp_attempts += 1
            if row.otp_attempts >= 5:
                row.status = "failed"
                emit(db, row, "transfer.failed", reason="Too many OTP attempts. No money was moved.")
            await db.commit()
            raise HTTPException(429 if row.otp_attempts >= 5 else 400, "Invalid OTP")
        row.status = "processing"
        row.otp_hash = None

        emit(db, row, "transfer.execute.requested")
        await db.commit()
        return response(row)

    @staticmethod
    async def process_authorized_transfer(event, db):
        row = (await db.execute(select(Transfer).where(
            Transfer.id == event["transfer_id"]).with_for_update())).scalar_one_or_none()
        if not row or row.status != "processing":
            return

        if str(row.sender_id) != str(event.get("sender_id")):
            raise ValueError("Transfer sender mismatch")

        wallets = (await db.execute(select(UserWallet).where(
            UserWallet.customer_id.in_([row.sender_id, row.recipient_id])
        ).order_by(UserWallet.customer_id).with_for_update())).scalars().all()
        by_id = {wallet.customer_id: wallet for wallet in wallets}
        
        sender, recipient = by_id.get(row.sender_id), by_id.get(row.recipient_id)
        if not sender or not recipient or sender.current_balance < row.amount:
            row.status = "failed"
            emit(db, row, "transfer.failed", reason="Insufficient funds or wallet unavailable. No money was moved.")
        else:
            sender.current_balance -= row.amount
            recipient.current_balance += row.amount
            row.status = "completed"
            emit(db, row, "transfer.completed", recipient_id=str(row.recipient_id),
                 amount=str(row.amount), reference=str(row.id))
        await db.commit()

    @staticmethod
    async def resend_transfer_otp(transfer_id, user, db):
        row = await owned(db, transfer_id, user)
        if row.status != "awaiting_otp" or row.otp_attempts >= 5:
            raise HTTPException(400, "Transfer can no longer be authorized")
        
        now = datetime.now(timezone.utc)
        if row.otp_expires_at and row.otp_expires_at > now + timedelta(minutes=9):
            raise HTTPException(429, "Please wait a minute before requesting another code")
        otp = f"{secrets.randbelow(1000000):06d}"
        row.otp_hash = hashlib.sha256(otp.encode()).hexdigest()

        from app.models.transfer_quote import TransferQuote
        quote = (await db.execute(select(TransferQuote).where(TransferQuote.transfer_id == row.id))).scalar_one_or_none()
        if quote is not None and quote.expires_at <= now:
            raise HTTPException(409, "Quote expired. Review a new transfer.")
        if quote is not None and quote.otp_last_sent_at and quote.otp_last_sent_at > now - timedelta(minutes=1):
            raise HTTPException(429, "Please wait a minute before requesting another code")
        if quote is not None:
            quote.otp_last_sent_at = now
        row.otp_expires_at = min(now + timedelta(minutes=10), quote.expires_at) if quote else now + timedelta(minutes=10)
        emit(db, row, "transfer.otp.requested", user_email=user["email"], otp=otp)
        await db.commit()
        return response(row)

    @staticmethod
    async def cancel_transfer(transfer_id, user, db):
        row = await owned(db, transfer_id, user)
        if row.status in ("awaiting_confirmation", "awaiting_otp", "pending"):
            row.status = "cancelled"
            row.otp_hash = None
            await db.commit()

        elif row.status != "cancelled":
            raise HTTPException(409, "Transfer is already processing or finished")
        return response(row)

    @staticmethod
    async def process_transfer_request(event, db):
        VerifyOTP(otp=event.get("otp", ""))
        try:
            body = StartTransfer(recipient_id=event["recipient_id"], recipient_name=event.get("recipient_name"), amount=event["amount"],
                idempotency_key=event["idempotency_key"], conversation_id=event.get("conversation_id"))
            
        except ValidationError as error:
            raise HTTPException(422, "Invalid transfer details") from error
        return await TransferController._create(body, {"id": event["sender_id"]}, db, event)

    @staticmethod
    async def process_transfer_confirmation(event, db):
        result = await TransferController.verify_transfer_otp(event["transfer_id"], VerifyOTP(otp=event["otp"]),
            {"id": event["sender_id"], "role": "buyer"}, db)
        if result["status"] == "processing":
            await TransferController.process_authorized_transfer(event, db)
