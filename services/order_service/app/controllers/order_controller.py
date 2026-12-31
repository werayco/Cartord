from functools import partial
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
import aiohttp
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.logging import logger
from app.core.schemas import OrderPayload, OrderStatus
from app.core.utils import update_inventory, get_customer_name
from app.models.order import Order
from app.models.inventory_operation import InventoryOperation
from app.models.outbox import OutboxEvent
from app.services.idempotency import idempotency

class OrderController:
    @staticmethod
    async def place_order(
        payload: list[OrderPayload],
        current_user: dict[str, Any],
        db: AsyncSession,
        idempotency_key: str,
    ):

        user_id = current_user.get("id")

        email = current_user.get("email")
        customer_name = await get_customer_name(current_user)

        operation = partial(
            OrderController.create_orders, payload, str(user_id), email, db, customer_name
        )

        logger.info(
            f"Placing {len(payload)} orders for user_id: {user_id} "
            f"with idempotency_key: {idempotency_key}"
        )

        result = await idempotency(
            idempotency_key=idempotency_key, user_id=str(user_id), operation=operation
        )

        if result["status"] == "processing":
            raise HTTPException(status_code=409, detail=result["message"])

        return result["result"]

    @staticmethod
    async def create_orders(
        payload: list[OrderPayload], user_id: str, email: str, db: AsyncSession, customer_name: str | None = None
    ) -> list[dict[str, Any]]:

        if not payload:
            raise HTTPException(status_code=422, detail="Cart must contain at least one item")
        quantities = {}
        for item in payload:
            quantities[item.sku] = quantities.get(item.sku, 0) + item.quantity
        reserved = []
        committed = False
        try:
            for sku, quantity in quantities.items():
                reservation = await update_inventory(sku=sku, reserved_quantity=quantity)
                if reservation.get("status") != "successful":
                    raise HTTPException(status_code=409, detail=f"Unable to reserve {sku}")
                reserved.append({"sku": sku, "quantity": quantity, "reservation": reservation})
            items = []
            for line in reserved:
                reservation = line["reservation"]
                amount = Decimal(str(reservation["unit_price"])) * line["quantity"]
                items.append({
                    "sku": line["sku"],
                    "item_name": reservation.get("item_name") or line["sku"],
                    "item_quantity": line["quantity"],
                    "item_amount": str(amount),
                    "seller_id": str(reservation["seller_id"]) if reservation.get("seller_id") else None,
                })
            single = len(items) == 1
            order_entry = Order(
                sku=items[0]["sku"] if single else None,
                unit_price=reserved[0]["reservation"]["unit_price"] if single else None,
                customer_id=UUID(user_id),
                quantity=sum(item["item_quantity"] for item in items),
                seller_id=UUID(items[0]["seller_id"]) if single and items[0]["seller_id"] else None,
                order_items=items,
            )
            db.add(order_entry)
            await db.flush()
            response = {
                "order_id": str(order_entry.id),
                "payment_id": str(uuid4()),
                "sku": order_entry.sku,
                "quantity": order_entry.quantity,
                "unit_price": str(order_entry.unit_price) if single else None,
                "total_amount": str(order_entry.total_amount),
                "order_items": items,
                "status": "created",
            }
            db.add(OutboxEvent(
                event_type="order.created",
                aggregate_id=str(order_entry.id),
                payload={**response, "customer_id": user_id, "email": email, "customer_name": customer_name},
            ))
            await db.commit()
            committed = True
            return [response]
        except Exception:
            await db.rollback()
            if not committed:
                for line in reversed(reserved):
                    try:
                        await update_inventory(sku=line["sku"], reserved_quantity=-line["quantity"])
                    except Exception:
                        logger.exception("Failed to release reservation for %s", line["sku"])
            raise

    @staticmethod
    async def create_order(payload: OrderPayload, user_id: str, email: str, db: AsyncSession):
        return (await OrderController.create_orders([payload], user_id, email, db))[0]

    @staticmethod
    def _inventory_lines(order):
        return order.order_items or [{"sku": order.sku, "item_quantity": order.quantity}]

    @staticmethod
    async def confirm_order(payment_event: dict, db: AsyncSession):
        from app.services.inventory_finalization import initialize
        await initialize(payment_event, db, "commit")

    @staticmethod
    async def fail_order(payment_event: dict, db: AsyncSession):
        from app.services.inventory_finalization import initialize
        await initialize(payment_event, db, "release")

    @staticmethod
    def _order_record(order, inventory_status=None) -> dict:

        return {
            "id": str(order.id),
            "sku": order.sku,
            "quantity": order.quantity,
            "unit_price": str(order.unit_price) if order.unit_price is not None else None,
            "total_amount": str(order.total_amount),
            "order_items": [{key: str(item[key]) if key == "item_amount" else item[key] for key in ("sku", "item_name", "item_quantity", "item_amount")} for item in order.order_items],
            "status": order.status.value,
            "inventory_status": inventory_status or ("not_requested" if order.status == OrderStatus.PENDING else "unknown_legacy"),
            "created_at": order.created_at.isoformat() if order.created_at else None,
        }

    @staticmethod
    async def get_summary(current_user, db):

        try:
            if not current_user or not current_user.get("id"):
                return {
                    "error": "INVALID_USER",
                    "message": "Unable to identify the signed-in customer.",
                }

            try:
                customer_id = UUID(current_user["id"])

            except (ValueError, TypeError):
                return {
                    "error": "INVALID_USER_ID",
                    "message": "The signed-in customer's ID is invalid.",
                }

            result = await db.execute(
                select(Order)
                .where(Order.customer_id == customer_id)
                .order_by(Order.created_at.desc())
            )

            orders = result.scalars().all()
            operations = (await db.execute(select(InventoryOperation).where(
                InventoryOperation.order_id.in_([order.id for order in orders])))).scalars().all() if orders else []
            inventory_states = {operation.order_id: operation.status for operation in operations}

            successful = []

            failed = []

            delivered = []

            for order in orders:
                order_info = (
                    f"Order {order.id}: "
                    f"{order.quantity} units, "
                    f"status: {order.status.value}"
                )

                if order.status == OrderStatus.DELIVERED:
                    successful.append(order_info)

                    delivered.append(order)

                elif order.status in {
                    OrderStatus.CANCELLED,
                    OrderStatus.FAILED,
                }:
                    failed.append(order_info)

                else:
                    successful.append(order_info)

            paid_orders = [order for order in orders if order.status in {
                OrderStatus.CONFIRMED, OrderStatus.SHIPPED, OrderStatus.DELIVERED,
            }]
            total_spend = sum((order.total_amount for order in paid_orders), Decimal("0.00"))

            product_quantities = {}

            for order in delivered:
                for item in OrderController._inventory_lines(order):
                    product_quantities[item["sku"]] = product_quantities.get(item["sku"], 0) + item["item_quantity"]

            most_ordered_products = sorted(
                product_quantities.items(),
                key=lambda item: item[1],
                reverse=True,
            )

            lines = [
                "Order summary for the signed-in customer:",
                "",
                f"Total orders: {len(orders)}",
                f"Delivered orders: {len(delivered)}",
                f"Total spend: {total_spend:.2f}",
                "",
                "Successful/active orders:",
            ]

            if successful:
                lines.extend(f"- {order}" for order in successful)

            else:
                lines.append("- None")

            lines.extend(["", "Failed/cancelled orders:"])

            if failed:
                lines.extend(f"- {order}" for order in failed)

            else:
                lines.append("- None")

            lines.extend(["", "Most-ordered products:"])

            if most_ordered_products:
                lines.extend(
                    f"- {sku}: {quantity} units"
                    for sku, quantity in most_ordered_products
                )

            else:
                lines.append("- No delivered orders.")

            return {
                "message": "\n".join(lines),
                "status": "successful",
                "total_orders": len(orders),
                "delivered_orders": len(delivered),
                "total_spend": str(total_spend),
                "orders": [OrderController._order_record(order, inventory_states.get(order.id)) for order in orders],
            }

        except Exception:
            return {
                "error": "SUMMARY_ERROR",
                "message": "Unable to retrieve the order summary at this time.",
            }
