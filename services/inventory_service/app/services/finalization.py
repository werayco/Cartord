"""Apply a complete order once, atomically with its receipt and result outbox."""
from datetime import datetime, timezone
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload
from app.models import Inventory, OutboxEvent
from app.models.finalization import InventoryFinalization
from app.services.inventory_events import inventory_event_payload


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=50)
    quantity: int = Field(gt=0, strict=True)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    operation_id: UUID
    order_id: UUID
    action: Literal["commit", "release"]
    items: list[Item] = Field(min_length=1, max_length=1000)


def canonical_items(command):
    quantities = {}
    for item in command.items:
        quantities[item.sku] = quantities.get(item.sku, 0) + item.quantity
    return [{"sku": sku, "quantity": quantity} for sku, quantity in sorted(quantities.items())]


def stock_error(items, records, action):
    by_sku = {record.sku: record for record in records}
    for item in items:
        record = by_sku.get(item["sku"])
        if record is None:
            return "inventory_item_missing"
        if record.reserved_quantity < item["quantity"]:
            return "reservation_insufficient"
        if action == "commit" and record.available_quantity < item["quantity"]:
            return "stock_insufficient"
    return None


async def apply_command(payload, db):
    command = Command.model_validate(payload)
    items = canonical_items(command)
    async with db.begin():
        # Unique order ID serializes duplicate and conflicting commands, including
        # concurrent first deliveries. No receipt can commit without its mutations.
        await db.execute(insert(InventoryFinalization).values(order_id=command.order_id,
            operation_id=command.operation_id, action=command.action, items=items,
            status="pending", created_at=datetime.now(timezone.utc)).on_conflict_do_nothing(index_elements=["order_id"]))
        receipt = (await db.execute(select(InventoryFinalization).where(
            InventoryFinalization.order_id == command.order_id).with_for_update())).scalar_one()
        if (receipt.operation_id != command.operation_id or receipt.action != command.action or receipt.items != items):
            raise ValueError("Conflicting inventory command for order")
        if receipt.status == "pending":
            records = (await db.execute(select(Inventory).where(
                Inventory.sku.in_([item["sku"] for item in items])).order_by(Inventory.sku)
                .options(selectinload(Inventory.images)).with_for_update())).scalars().all()
            receipt.error = stock_error(items, records, command.action)
            if receipt.error:
                # No cart line is changed when any line fails validation.
                receipt.status = "needs_review"
            else:
                by_sku = {record.sku: record for record in records}
                for item in items:
                    record = by_sku[item["sku"]]
                    record.reserved_quantity -= item["quantity"]
                    if command.action == "commit":
                        record.available_quantity -= item["quantity"]
                    db.add(OutboxEvent(event_type="inventory.updated", aggregate_id=str(record.id),
                        payload=inventory_event_payload(record)))
                receipt.status = "completed"
        # Re-emit the saved result on replay: repairs a lost acknowledgement without
        # applying stock again. Each delivery gets a fresh outbox event ID.
        db.add(OutboxEvent(event_type="inventory.finalization.result", aggregate_id=str(command.order_id), payload={
            "operation_id": str(receipt.operation_id), "order_id": str(receipt.order_id),
            "action": receipt.action, "status": receipt.status, "error": receipt.error,
        }))
