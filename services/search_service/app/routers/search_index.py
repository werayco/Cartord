from fastapi import APIRouter, Depends, Query


from app.core.utils import get_current_user

from app.services.elasticsearch_client import elasticsearch_client


search_router = APIRouter(prefix="/api/v1/search", tags=["search"])


@search_router.get("/items")
async def get_item(query: str, current_user=Depends(get_current_user)):
    return {"response": await elasticsearch_client.search_documents(query)}


@search_router.get("/items/all")
async def get_all_items(current_user=Depends(get_current_user)):
    return {"response": await elasticsearch_client.get_all_documents()}


@search_router.get("/items/by-price")
async def get_items_by_price(
    max_price: float = Query(..., gt=0),
    min_price: float = Query(0, ge=0),
    query: str | None = Query(None),
    limit: int = Query(20, ge=1, le=50),
    current_user=Depends(get_current_user),
):
    if min_price > max_price:
        return {"response": [], "error": "min_price cannot exceed max_price"}
    return {
        "response": await elasticsearch_client.search_by_price(
            max_price=max_price, min_price=min_price, query=query, limit=limit
        )
    }
