"""Read-only report by default; --retry-due republishes existing pending commands."""
import argparse
import asyncio
import json
from sqlalchemy import func, select
from app.core.schemas import OrderStatus
from app.db.session import AsyncSessionLocal, engine
from app.models.order import Order
from app.models.inventory_operation import InventoryOperation
from app.services.inventory_finalization import retry_due


async def report(db):
    counts = (await db.execute(select(InventoryOperation.status, func.count()).group_by(InventoryOperation.status))).all()
    legacy = select(Order.id).outerjoin(InventoryOperation, InventoryOperation.order_id == Order.id).where(
        Order.status != OrderStatus.PENDING, InventoryOperation.id.is_(None))
    legacy_count = (await db.execute(select(func.count()).select_from(legacy.subquery()))).scalar_one()
    ids = (await db.execute(legacy.order_by(Order.created_at).limit(100))).scalars().all()
    review = (await db.execute(select(InventoryOperation).where(
        InventoryOperation.status != "completed").order_by(InventoryOperation.created_at).limit(100))).scalars().all()
    return {"counts": dict(counts), "legacy_requires_review_count": legacy_count,
            "legacy_order_ids_sample": [str(value) for value in ids],
            "unfinished_sample": [{"order_id": str(row.order_id), "operation_id": str(row.id),
                "status": row.status, "attempts": row.attempts, "error": row.error,
                "next_attempt_at": row.next_attempt_at.isoformat()} for row in review]}


async def main(retry):
    try:
        async with AsyncSessionLocal() as db:
            if retry:
                await retry_due(db)
            print(json.dumps(await report(db), indent=2))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry-due", action="store_true")
    asyncio.run(main(parser.parse_args().retry_due))
