"""Durable stock commands: the operation and every publication live in PostgreSQL."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from sqlalchemy import select
from app.core.logging import logger
from app.core.schemas import OrderStatus
from app.db.session import AsyncSessionLocal
from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.models.inventory_operation import InventoryOperation


def request_event(operation):
    return OutboxEvent(event_type="inventory.finalization.requested", aggregate_id=str(operation.order_id), payload={
        "version": 1, "operation_id": str(operation.id), "order_id": str(operation.order_id),
        "action": operation.action, "items": operation.items,
    })


async def initialize(payment_event, db, action):
    order_id = UUID(str(payment_event["order_id"]))
    async with db.begin():
        order = (await db.execute(select(Order).where(Order.id == order_id).with_for_update())).scalar_one_or_none()
        if order is None:
            raise ValueError("Payment references an unknown order")
        if order.status != OrderStatus.PENDING:
            # Never infer that a legacy final order still needs a stock mutation.
            return
        quantities = {}
        for item in order.order_items or [{"sku": order.sku, "item_quantity": order.quantity}]:
            sku, quantity = item["sku"], item["item_quantity"]
            if not sku or type(quantity) is not int or quantity <= 0:
                raise ValueError("Invalid persisted order items")
            quantities[sku] = quantities.get(sku, 0) + quantity
        now = datetime.now(timezone.utc)
        operation = InventoryOperation(id=uuid4(), order_id=order.id, action=action,
            items=[{"sku": sku, "quantity": qty} for sku, qty in sorted(quantities.items())],
            status="pending", attempts=1, created_at=now, next_attempt_at=now + timedelta(seconds=30))
        order.status = OrderStatus.CONFIRMED if action == "commit" else OrderStatus.CANCELLED
        db.add(operation)
        db.add(request_event(operation))
        # Context manager commits status, durable operation, and outbox together.


async def acknowledge(event, db):
    if event.get("status") not in ("completed", "needs_review"):
        raise ValueError("Invalid inventory result status")
    async with db.begin():
        operation = (await db.execute(select(InventoryOperation).where(
            InventoryOperation.id == UUID(event["operation_id"])).with_for_update())).scalar_one_or_none()
        if operation is None:
            raise ValueError("Unknown inventory operation")
        if str(operation.order_id) != event["order_id"] or operation.action != event["action"]:
            raise ValueError("Inventory result does not match operation")
        if operation.status != "pending":
            return
        operation.status = event["status"]
        operation.error = event.get("error")
        operation.completed_at = datetime.now(timezone.utc)


async def retry_due(db, now=None):
    now = now or datetime.now(timezone.utc)
    async with db.begin():
        operations = (await db.execute(select(InventoryOperation).where(
            InventoryOperation.status == "pending", InventoryOperation.next_attempt_at <= now
        ).order_by(InventoryOperation.next_attempt_at).limit(50).with_for_update(skip_locked=True))).scalars().all()
        for operation in operations:
            # A fresh outbox row is required: Debezium routes INSERTs, not a retry flag.
            db.add(request_event(operation))
            operation.attempts += 1
            operation.next_attempt_at = now + timedelta(seconds=min(300, 30 * 2 ** min(operation.attempts - 1, 4)))
        return len(operations)


async def reconcile_loop():
    while True:
        try:
            async with AsyncSessionLocal() as db:
                count = await retry_due(db)
                if count:
                    logger.info("Republished %s pending inventory operations", count)
        except Exception:
            logger.exception("Inventory reconciliation failed; pending operations remain durable")
        await asyncio.sleep(30)
