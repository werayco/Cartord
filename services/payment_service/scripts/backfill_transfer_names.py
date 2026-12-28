import asyncio
import json
import sys
from uuid import UUID

from sqlalchemy import select, update
from app.db.session import AsyncSessionLocal
from app.models import Transfer


async def main():
    mode = sys.argv[1]
    async with AsyncSessionLocal() as db:
        if mode == "missing":
            ids = (await db.execute(select(Transfer.recipient_id).where(
                Transfer.recipient_name.is_(None)
            ).distinct())).scalars().all()
            print(json.dumps([str(value) for value in ids]))
        elif mode == "apply":
            names = json.load(sys.stdin)
            validated = {}
            for key, name in names.items():
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Recipient names must be nonempty strings")
                validated[UUID(key)] = name.strip()
            count = 0
            for identifier, name in validated.items():
                result = await db.execute(update(Transfer).where(
                    Transfer.recipient_id == identifier,
                    Transfer.recipient_name.is_(None),
                ).values(recipient_name=name))
                count += result.rowcount
            await db.commit()
            print(f"Backfilled {count} transfer name snapshots.")
        else:
            raise ValueError("Expected missing or apply")


if __name__ == "__main__":
    asyncio.run(main())
