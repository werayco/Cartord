from fastapi import APIRouter, Depends, Query, Response
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.controllers.payment_controller import PaymentProcessorController
from app.core.schemas import WalletResponse, BuyerWalletResponse
from typing import Literal
from app.core.utils import get_current_user
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/wallets", tags=["payment"])

@router.get("/payments/{payment_id}")
async def payment_status(payment_id: UUID, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    return await PaymentProcessorController.get_payment_status(payment_id, db, current_user)

@router.get("/transfers")
async def transfer_history(limit: int = Query(20, ge=1, le=100),offset: int = Query(0, ge=0),db: AsyncSession = Depends(get_db),current_user=Depends(get_current_user),):
    return await PaymentProcessorController.get_transfer_history(db, current_user, limit, offset)

@router.get("/transfers/{transfer_id}")
async def transfer_status(transfer_id: UUID,db: AsyncSession = Depends(get_db),current_user=Depends(get_current_user)):
    return await PaymentProcessorController.get_transfer_status(transfer_id, db, current_user)

@router.get("/seller", response_model=WalletResponse)
async def get_seller_wallet(
    db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    return await PaymentProcessorController.get_seller_wallet(db, current_user)

@router.get("/buyers", response_model=BuyerWalletResponse, include_in_schema=False)
@router.get("/buyer", response_model=BuyerWalletResponse)
async def get_buyer_wallet(
    response: Response,
    db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user),
    display_currency: Literal["NGN", "USD", ""] = "NGN",
):
    response.headers["Cache-Control"] = "no-store"
    return await PaymentProcessorController.get_buyer_wallet(db, current_user, display_currency)
