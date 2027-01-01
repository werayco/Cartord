from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession
from app.controllers import wishlist_controller
from app.core.utils import get_current_user
from app.db.session import get_db

wishlist_router = APIRouter(prefix="/api/v1/inventory/wishlist", tags=["wishlist"])

@wishlist_router.get("")
async def list_wishlist(db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    return await wishlist_controller.list_wishlist(db, current_user)

@wishlist_router.put("/{sku}", status_code=204)
async def save_wishlist(sku: str, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    await wishlist_controller.save_wishlist(sku, db, current_user)
    return Response(status_code=204)


@wishlist_router.delete("/{sku}", status_code=204)
async def remove_wishlist(sku: str, db: AsyncSession = Depends(get_db), current_user=Depends(get_current_user)):
    await wishlist_controller.remove_wishlist(sku, db, current_user)
    return Response(status_code=204)
