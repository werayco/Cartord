import json
import secrets
from app.core.schemas import Start, Confirm
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, or_
from app.core.utils import get_current_user_dep
from app.db.session import get_db
from app.db.redis_client import redis_client
from app.models.buyer import Buyer
from app.models.outbox import OutboxEvent

router = APIRouter(prefix="/api/v1/auth/transfers", tags=["transfers"])

@router.post("")
async def start(body: Start, user=Depends(get_current_user_dep(Buyer)), db=Depends(get_db)):
    recipient = (await db.execute(select(Buyer).where(or_(Buyer.username == body.recipient.strip(), Buyer.email == body.recipient.strip())))).scalar_one_or_none()
    if recipient is None:
        raise HTTPException(404, "Recipient does not exist")

    if recipient.id == user.id:
        raise HTTPException(400, "Choose another recipient")

    if not redis_client.set(f"manual-transfer:rate:{user.id}", "1", nx=True, ex=60):
        raise HTTPException(429, "Please wait a minute before requesting another code")
    
    transfer_id = str(uuid4())
    otp = f"{secrets.randbelow(1000000):06d}"

    payload = dict(transfer_id=transfer_id, idempotency_key=transfer_id, sender_id=str(user.id), recipient_id=str(recipient.id), amount=str(body.amount), otp=otp)

    redis_client.setex(f"manual-transfer:{transfer_id}", 600, json.dumps(payload))

    for kind, data in [("transfer.initiate.requested", payload), ("transfer.otp.requested", dict(transfer_id=transfer_id, user_email=user.email, otp=otp))]:
        db.add(OutboxEvent(event_type=kind, aggregate_id=transfer_id, payload=data))

    await db.commit()
    return dict(id=transfer_id, recipient=dict(name=recipient.name, username=recipient.username), status="otp_requested", message="Your verification email has been queued.")

@router.post("/{transfer_id}/verify-otp")
async def confirm(transfer_id: UUID, body: Confirm, user=Depends(get_current_user_dep(Buyer)), db=Depends(get_db)):
    key = f"manual-transfer:{transfer_id}"
    raw = redis_client.get(key)

    if not raw:
        raise HTTPException(400, "Transfer expired; start again")

    data = json.loads(raw)
    if data["sender_id"] != str(user.id):
        raise HTTPException(404, "Transfer not found")
    
    attempts = redis_client.incr(key + ":attempts")

    redis_client.expire(key + ":attempts", 600)
    if attempts > 5:
        raise HTTPException(429, "Too many attempts; start again")

    if not secrets.compare_digest(body.otp, data["otp"]):
        raise HTTPException(400, "Invalid OTP")

    db.add(OutboxEvent(event_type="transfer.confirm.requested", aggregate_id=str(transfer_id), payload=dict(transfer_id=str(transfer_id), sender_id=str(user.id), otp=body.otp)))
    
    await db.commit()
    return dict(id=str(transfer_id), status="processing")
