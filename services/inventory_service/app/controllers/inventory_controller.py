from decimal import Decimal
import secrets


from fastapi import HTTPException, Request, status

from sqlalchemy import inspect, select

from sqlalchemy.orm import selectinload

from sqlalchemy.ext.asyncio import AsyncSession


from app.core import generate_skus, logger, settings, to_json_safe

from app.core.schemas import *

from app.models import Inventory, OutboxEvent

from app.services.inventory_events import inventory_event_payload


ALLOW_ROLES = (Roles.ADMIN.value, Roles.SELLER.value)


class InventoryCRUD:
    @staticmethod
    async def search_available_by_price(
        db: AsyncSession,
        max_price: Decimal,
        min_price: Decimal = Decimal("0"),
        query_text: str | None = None,
        limit: int = 20,
    ):
        query = select(Inventory).options(selectinload(Inventory.images)).where(
            Inventory.is_active.is_(True),
            Inventory.unit_price >= min_price,
            Inventory.unit_price <= max_price,
            (Inventory.available_quantity - Inventory.reserved_quantity) > 0,
        )
        if query_text and query_text.strip():
            pattern = f"%{query_text.strip()}%"
            query = query.where(
                Inventory.name.ilike(pattern)
                | Inventory.description.ilike(pattern)
                | Inventory.sku.ilike(pattern)
            )
        result = await db.execute(
            query.order_by(Inventory.unit_price.asc()).limit(limit)
        )
        return [inventory_event_payload(record) for record in result.scalars().all()]

    @staticmethod
    async def add_inventory_item(
        db: AsyncSession, inventory: InventorySchema, current_user: dict
    ):

        if current_user.get("role") not in ALLOW_ROLES:
            raise HTTPException(
                status_code=403,
                detail="You do not have the necessary permission to add a product. Contact your admin or inventory manager.",
            )
        if current_user.get("role") == Roles.SELLER.value and not current_user.get("is_verified"):
            raise HTTPException(status_code=403, detail="Verify your email before uploading inventory.")

        try:
            payload = inventory.model_dump()

            payload["seller_id"] = current_user.get("id")

            (sku,) = await generate_skus(db, 1)

            payload["sku"] = sku

            record = Inventory(**payload, images=[])

            db.add(record)

            await db.flush()

            payload["id"] = record.id

            db.add(
                OutboxEvent(
                    event_type="inventory.created",
                    aggregate_id=str(record.id),
                    payload=inventory_event_payload(record),
                )
            )

            await db.commit()

            await db.refresh(record)

            return {"message": "Inventory item added successfully", "sku": sku}

        except Exception as e:
            await db.rollback()

            logger.exception("Inventory creation failed")

            raise HTTPException(status_code=500, detail=str(e)) from e

    @staticmethod
    async def add_inventory_items(
        db: AsyncSession, inventory: InventorySchemaList, current_user: dict
    ):

        if current_user.get("role") not in ALLOW_ROLES:
            raise HTTPException(
                status_code=403,
                detail="You do not have the necessary permission to add a product. Contact your admin or inventory manager.",
            )
        if current_user.get("role") == Roles.SELLER.value and not current_user.get("is_verified"):
            raise HTTPException(status_code=403, detail="Verify your email before uploading inventory.")

        try:
            payloads: list = inventory.model_dump()

            skus = await generate_skus(db, len(payloads))

            for item, sku in zip(payloads, skus):
                item["seller_id"] = current_user.get("id")

                item["sku"] = sku

            records = [Inventory(**item, images=[]) for item in payloads]

            db.add_all(records)

            await db.flush()

            for item_dict, db_record in zip(payloads, records):
                item_dict["id"] = db_record.id

                db.add(
                    OutboxEvent(
                        event_type="inventory.created",
                        aggregate_id=str(db_record.id),
                        payload=inventory_event_payload(db_record),
                    )
                )

            await db.commit()

            return {"message": "Inventory items added successfully", "skus": skus}

        except Exception as e:
            await db.rollback()

            logger.exception("Bulk inventory creation failed")

            raise HTTPException(status_code=500, detail=str(e)) from e

    @staticmethod
    async def delete_inventory_item(
        db: AsyncSession,
        inventory: InventorySchema,
        current_user: dict,
    ):

        role = current_user.get("role")

        user_id = current_user.get("id")

        if role not in ALLOW_ROLES:
            raise HTTPException(
                status_code=403,
                detail="Permission denied.",
            )

        result = await db.execute(
            select(Inventory)
            .options(selectinload(Inventory.images))
            .where(Inventory.sku == inventory.sku)
        )

        record = result.scalar_one_or_none()

        if not record:
            raise HTTPException(
                status_code=404,
                detail="Inventory item not found",
            )

        if role == Roles.SELLER.value and str(record.seller_id) != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="Permission denied.",
            )

        try:
            record_dict = {
                col.key: getattr(record, col.key)
                for col in inspect(record).mapper.column_attrs
            }

            db.add(
                OutboxEvent(
                    event_type="inventory.deleted",
                    aggregate_id=str(record.id),
                    payload=to_json_safe(record_dict),
                )
            )

            await db.delete(record)

            await db.commit()

            return {"message": "Inventory item deleted successfully"}

        except Exception as e:
            await db.rollback()

            logger.exception("Inventory deletion failed")

            raise HTTPException(
                status_code=500,
                detail="Failed to delete inventory item",
            ) from e

    @staticmethod
    async def update_inventory_item(
        db: AsyncSession,
        inventory: InventorySchema,
        current_user: dict,
    ):

        role = current_user.get("role")

        user_id = current_user.get("id")

        if role not in ALLOW_ROLES:
            raise HTTPException(
                status_code=403,
                detail="Permission denied.",
            )

        result = await db.execute(
            select(Inventory)
            .options(selectinload(Inventory.images))
            .where(Inventory.sku == inventory.sku)
        )

        record = result.scalar_one_or_none()

        if not record:
            raise HTTPException(
                status_code=404,
                detail="Inventory item not found",
            )

        if role == Roles.SELLER.value and str(record.seller_id) != str(user_id):
            raise HTTPException(
                status_code=403,
                detail="Permission denied.",
            )

        try:
            update_data = inventory.model_dump(exclude_unset=True)

            update_data.pop("sku", None)

            update_data.pop("seller_id", None)

            update_data.pop("id", None)

            for key, value in update_data.items():
                setattr(record, key, value)

            await db.flush()

            db.add(
                OutboxEvent(
                    event_type="inventory.updated",
                    aggregate_id=str(record.id),
                    payload=inventory_event_payload(record),
                )
            )

            await db.commit()

            await db.refresh(record)

            return {"message": "Inventory item updated successfully"}

        except Exception as e:
            await db.rollback()

            logger.exception("Inventory update failed")

            raise HTTPException(
                status_code=500,
                detail="Failed to update inventory item",
            ) from e

    @staticmethod
    async def reserve_inventory(
        inventory: InventoryReserve, req: Request, db: AsyncSession
    ):

        incoming_key = req.headers.get("SHARED_API_KEY")

        if not incoming_key or not secrets.compare_digest(
            incoming_key, settings.SERVICE_SHARED_KEY
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing shared API key",
            )

        result = await db.execute(
            select(Inventory).where(Inventory.sku == inventory.sku).with_for_update()
        )

        record = result.scalar_one_or_none()

        if not record:
            raise HTTPException(status_code=404, detail="Inventory item not found")

        if record.reserved_quantity + inventory.reserved_quantity < 0:
            raise HTTPException(status_code=409, detail="Cannot release more than reserved stock")

        free = record.available_quantity - record.reserved_quantity

        if free < inventory.reserved_quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for SKU {inventory.sku}: available {free}, requested {inventory.reserved_quantity}",
            )

        try:
            record.reserved_quantity += inventory.reserved_quantity

            await db.commit()

            await db.refresh(record)

            return {
                "message": "Inventory reserved successfully",
                "remaining_quantity": record.available_quantity
                - record.reserved_quantity,
                "status": "successful",
                "unit_price": str(record.unit_price),
                "item_name": record.name,
                "seller_id": record.seller_id,
            }

        except Exception as e:
            await db.rollback()

            raise HTTPException(status_code=500, detail=str(e))

    @staticmethod
    async def commit_sale(sale: InventoryCommit, req: Request, db: AsyncSession):

        incoming_key = req.headers.get("SHARED_API_KEY")

        if not incoming_key or not secrets.compare_digest(
            incoming_key, settings.SERVICE_SHARED_KEY
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing shared API key",
            )

        if sale.quantity < 1:
            raise HTTPException(status_code=400, detail="Quantity must be at least 1")

        result = await db.execute(
            select(Inventory)
            .where(Inventory.sku == sale.sku).with_for_update()
            .options(selectinload(Inventory.images))
        )

        record = result.scalar_one_or_none()

        if not record:
            raise HTTPException(status_code=404, detail="Inventory item not found")

        if (
            record.reserved_quantity < sale.quantity
            or record.available_quantity < sale.quantity
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot complete sale for SKU {sale.sku}",
            )

        try:
            record.available_quantity -= sale.quantity

            record.reserved_quantity -= sale.quantity

            await db.flush()

            db.add(
                OutboxEvent(
                    event_type="inventory.updated",
                    aggregate_id=str(record.id),
                    payload=inventory_event_payload(record),
                )
            )

            await db.commit()

            await db.refresh(record)

            return {
                "message": "Sale recorded",
                "available_quantity": record.available_quantity,
                "reserved_quantity": record.reserved_quantity,
                "status": "successful",
            }

        except Exception as e:
            await db.rollback()

            raise HTTPException(status_code=500, detail=str(e))

    @staticmethod
    async def get_inventory_item(db: AsyncSession, current_user: dict):

        query = select(Inventory).options(selectinload(Inventory.images))

        if current_user.get("role") == Roles.SELLER.value:
            seller_id = current_user.get("id")

            if not seller_id:
                raise HTTPException(
                    status_code=403, detail="Seller identity is missing"
                )

            query = query.where(Inventory.seller_id == seller_id)

        result = await db.execute(query)

        records = result.scalars().all()

        return [inventory_event_payload(record) for record in records]
