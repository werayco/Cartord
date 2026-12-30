from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.controllers.payment_controller import PaymentProcessorController
from app.core.schemas import VerifyOTP
from app.core.utils import get_current_user
from app.db.session import get_db
from app.services.transfer_quotes import QuoteRequest, create_transfer_with_quote, confirm_transfer

router = APIRouter(prefix="/api/v1/wallets/transfers", tags=["transfers"])

@router.post("", status_code=201)
async def start(body: QuoteRequest, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await create_transfer_with_quote(body, user, db)

@router.post("/{transfer_id}/confirm")
async def confirm(transfer_id: UUID, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await confirm_transfer(transfer_id, user, db)

@router.post("/{transfer_id}/verify-otp")
async def verify(transfer_id: UUID, body: VerifyOTP, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await PaymentProcessorController.verify_transfer_otp(transfer_id, body, user, db)

@router.post("/{transfer_id}/resend-otp")
async def resend(transfer_id: UUID, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await PaymentProcessorController.resend_transfer_otp(transfer_id, user, db)

@router.post("/{transfer_id}/cancel")
async def cancel(transfer_id: UUID, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await PaymentProcessorController.cancel_transfer(transfer_id, user, db)
