from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.product import Inventory
from app.models.wishlist import Wishlist
from app.services.inventory_events import image_response

def owner(current_user: dict) -> UUID:
    if current_user.get("role") != "buyer":
        raise HTTPException(status_code=403, detail="Buyer access required")
    try:
        return UUID(str(current_user["id"]))
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Invalid user identity")
    

async def list_wishlist(db: AsyncSession, current_user: dict):
    user_id = owner(current_user)
    rows = (await db.execute(select(Wishlist, Inventory).join(Inventory, Inventory.sku == Wishlist.sku)
        .options(selectinload(Inventory.images)).where(Wishlist.user_id == user_id)
        .order_by(Wishlist.created_at.desc(), Wishlist.id))).all()
    return [{"id": entry.id, "sku": entry.sku, "created_at": entry.created_at, "updated_at": entry.updated_at,
        "product": {"sku": product.sku, "name": product.name, "description": product.description,
            "unit_price": str(product.unit_price), "available_quantity": max(0, product.available_quantity - product.reserved_quantity) if product.is_active else 0,
            "reserved_quantity": product.reserved_quantity,
            "images": [image_response(image) for image in product.images if image.status == "ready"]}}
        for entry, product in rows]


async def save_wishlist(sku: str, db: AsyncSession, current_user: dict):
    user_id = owner(current_user)
    async with db.begin():
        product = (await db.execute(select(Inventory).where(Inventory.sku == sku, Inventory.is_active.is_(True)).with_for_update())).scalar_one_or_none()
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        await db.execute(insert(Wishlist).values(user_id=user_id, sku=sku)
            .on_conflict_do_nothing(constraint="uq_wishlist_user_sku"))

async def remove_wishlist(sku: str, db: AsyncSession, current_user: dict):
    user_id = owner(current_user)
    async with db.begin():
        await db.execute(delete(Wishlist).where(Wishlist.user_id == user_id, Wishlist.sku == sku))
