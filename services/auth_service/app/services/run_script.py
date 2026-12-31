import argparse
import asyncio

from sqlalchemy import or_, select

from app.core.schemas import Roles
from app.core.utils import hash_password
from app.db.session import AsyncSessionLocal
from app.models import Buyer, Seller
from app.models.outbox import OutboxEvent


DEFAULT_BUYER = {
    "email": "emilokan@example.com",
    "username": "tinubu",
    "name": "jagaban dondada",
    "password": "emilokanforever",
    "shipping_address": "742 Evergreen Terrace, Springfield, IL 62704",
}

DEFAULT_SELLER = {
    "email": "sofia.martinez@example.com",
    "username": "sofia_martinez",
    "name": "Sofia Martinez",
    "password": "S3ll3r!Secure",
    "shipping_address": "1200 Market Street, Suite 400, San Francisco, CA 94103",
}


async def create_buyer(db, data: dict) -> None:
    result = await db.execute(
        select(Buyer).where(
            or_(Buyer.email == data["email"], Buyer.username == data["username"])
        )
    )
    if result.scalar_one_or_none():
        print(f"Buyer '{data['username']}' already exists")
        return

    buyer = Buyer(
        email=data["email"],
        username=data["username"],
        name=data["name"],
        password=hash_password(data["password"]),
        shipping_address=data["shipping_address"],
    )
    db.add(buyer)
    await db.flush()
    db.add(
        OutboxEvent(
            event_type="buyer.registered",
            aggregate_id=str(buyer.id),
            payload={
                "customer_id": str(buyer.id),
                "email": buyer.email,
                "username": buyer.username,
                    "name": buyer.name,
            },
        )
    )
    print(f"Created buyer '{buyer.username}' ({buyer.email})")


async def create_seller(db, data: dict) -> None:
    result = await db.execute(
        select(Seller).where(
            or_(Seller.email == data["email"], Seller.username == data["username"])
        )
    )
    if result.scalar_one_or_none():
        print(f"Seller '{data['username']}' already exists")
        return

    seller = Seller(
        email=data["email"],
        username=data["username"],
        name=data["name"],
        password=hash_password(data["password"]),
        role=Roles.SELLER,
    )
    db.add(seller)
    await db.flush()
    db.add(
        OutboxEvent(
            event_type="seller.registered",
            aggregate_id=str(seller.id),
            payload={
                "customer_id": str(seller.id),
                "email": seller.email,
                "username": seller.username,
            },
        )
    )
    print(f"Created seller '{seller.username}' ({seller.email})")


async def seed_accounts(buyer_password=None, seller_password=None) -> None:
    buyer = {**DEFAULT_BUYER, "password": buyer_password or DEFAULT_BUYER["password"]}
    seller = {**DEFAULT_SELLER, "password": seller_password or DEFAULT_SELLER["password"]}
    async with AsyncSessionLocal() as db:
        try:
            await create_buyer(db, buyer)
            await create_seller(db, seller)
            await db.commit()
        except Exception:
            await db.rollback()
            raise


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buyer-password", default=DEFAULT_BUYER["password"])
    parser.add_argument("--seller-password", default=DEFAULT_SELLER["password"])
    args = parser.parse_args()
    await seed_accounts(args.buyer_password, args.seller_password)


if __name__ == "__main__":
    asyncio.run(main())
