from typing import Any
from uuid import UUID


from fastapi import APIRouter, Depends, HTTPException

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.inventory_operation import InventoryOperation


from app.controllers.order_controller import OrderController

from app.core.schemas import OrderPayload, OrderResponse

from app.core.utils import get_current_user

from app.db.session import get_db


order_router = APIRouter(prefix="/api/v1/order", tags=["order"])


@order_router.post("/place/{idempotency_key}", response_model=list[OrderResponse])
async def place_order(
    payload: list[OrderPayload],
    idempotency_key: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):

    return await OrderController.place_order(payload, current_user, db, idempotency_key)


@order_router.get("/summary")
async def get_order_summary(
    current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db)
):

    return await OrderController.get_summary(current_user, db)


@order_router.get("/{order_id}")
async def get_order(
    order_id: UUID,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.order import Order
    order = await db.get(Order, order_id)
    if not order or str(order.customer_id) != str(current_user.get("id")):
        raise HTTPException(status_code=404, detail="Order not found")
    operation = (await db.execute(select(InventoryOperation).where(
        InventoryOperation.order_id == order.id))).scalar_one_or_none()
    return OrderController._order_record(order, operation.status if operation else None)
