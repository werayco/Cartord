import asyncio

import json

import os

import time

from urllib.parse import quote, urlparse
import requests


from datetime import datetime

from pathlib import Path

from uuid import uuid4

import boto3

from botocore.config import Config
from botocore.exceptions import ClientError


from dotenv import load_dotenv

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    Sequence,
    String,
    Table,
    func,
    select,
)

from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy.dialects.postgresql import UUID as PGUUID

from sqlalchemy.ext.asyncio import create_async_engine


load_dotenv(dotenv_path="./shared/compose_files/.env")


DATABASE_URL = os.getenv("INVENTORY_DATABASE_URL")

INVENTORY_JSON_PATH = Path(__file__).parent.parent / "inventory.json"
SEED_LIMIT = 30
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9100")
MINIO_PUBLIC_ENDPOINT = os.getenv("MINIO_PUBLIC_ENDPOINT", MINIO_ENDPOINT)
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", os.getenv("MINIO_ROOT_USER", "cartord"))
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", os.getenv("MINIO_ROOT_PASSWORD", "cartord-local-password"))
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "product-images")
MINIO_HEALTH_URL = os.getenv("MINIO_HEALTH_URL", f"{MINIO_ENDPOINT}/minio/health/ready")
S3_BUCKET = os.getenv("PRODUCT_IMAGE_S3_BUCKET", "").strip()
S3_REGION = os.getenv("PRODUCT_IMAGE_S3_REGION", os.getenv("AWS_REGION", "us-east-1"))


metadata = MetaData()

sku_sequence = Sequence("inventory_sku_seq", metadata=metadata)


inventory = Table(
    "inventory",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(100), nullable=False),
    Column("description", String(255), nullable=True),
    Column("unit_price", Numeric(10, 2), nullable=False),
    Column("sku", String(50), primary_key=True, autoincrement=False, unique=True),
    Column("available_quantity", Integer, nullable=False, default=0),
    Column("reserved_quantity", Integer, nullable=False, default=0),
    Column("seller_id", PGUUID(as_uuid=True), nullable=True),
    Column("is_active", Boolean, nullable=False, default=True),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
)


inventory_outbox_events = Table(
    "inventory_outbox_events",
    metadata,
    Column("id", PGUUID(as_uuid=True), primary_key=True),
    Column("event_type", String(255), nullable=False),
    Column("aggregate_id", String(255), nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("status", String(50), nullable=False),
    Column("attempts", Integer, nullable=False),
    Column("available_at", DateTime(timezone=True), nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=True),
    Column("last_error", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

inventory_product_images = Table(
    "inventory_product_images",
    metadata,
    Column("id", PGUUID(as_uuid=True), primary_key=True),
    Column("sku", String(50), nullable=False),
    Column("object_key", String(512), nullable=False),
    Column("content_type", String(100), nullable=False),
    Column("file_size", Integer, nullable=False),
    Column("alt_text", String(255), nullable=True),
    Column("sort_order", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def minio_client():
    return boto3.client(
        "s3",
        endpoint_url=MINIO_ENDPOINT,
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def storage_client():
    if S3_BUCKET:
        return boto3.client("s3", region_name=S3_REGION)
    return minio_client()


def _require_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    return url


def wait_for_minio() -> None:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            response = requests.get(_require_http_url(MINIO_HEALTH_URL), timeout=3)
            response.raise_for_status()
            client = minio_client()
            try:
                client.head_bucket(Bucket=MINIO_BUCKET)
            except ClientError as error:
                error_code = error.response.get("Error", {}).get("Code")
                if error_code not in {"404", "NoSuchBucket", "NotFound"}:
                    raise
                client.create_bucket(Bucket=MINIO_BUCKET)
            return
        except Exception as error:
            print(f"Waiting for MinIO: {error}")
            time.sleep(3)
    raise RuntimeError("MinIO did not become healthy within 120 seconds")


def wait_for_storage() -> None:
    if S3_BUCKET:
        client = storage_client()
        client.head_bucket(Bucket=S3_BUCKET)
        print(f"Using AWS S3 bucket {S3_BUCKET} in {S3_REGION}")
        return

    wait_for_minio()


def seed_image(item: dict, sku: str, image_id) -> dict:
    slug = quote(item["name"].lower().replace(" ", "-"), safe="-")
    source_url = _require_http_url(f"https://picsum.photos/seed/cartord-{slug}/640/640")
    response = requests.get(source_url, timeout=30)
    response.raise_for_status()
    content = response.content

    object_key = f"products/{sku}/{image_id.hex}.jpg"
    client = storage_client()
    bucket = S3_BUCKET or MINIO_BUCKET
    if S3_BUCKET:
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=content,
            ContentType="image/jpeg",
        )
    else:
        upload_url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": object_key, "ContentType": "image/jpeg", "ContentLength": len(content)},
            ExpiresIn=900,
        )
        upload_response = requests.put(
            _require_http_url(upload_url),
            data=content,
            headers={"Content-Type": "image/jpeg", "Content-Length": str(len(content))},
            timeout=30,
        )
        upload_response.raise_for_status()

    metadata = client.head_object(Bucket=bucket, Key=object_key)
    if int(metadata["ContentLength"]) != len(content):
        raise RuntimeError(f"Uploaded image size mismatch for {sku}")

    if S3_BUCKET:
        public_url = (
            f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/"
            f"{quote(object_key, safe='/')}"
        )
    else:
        public_url = f"{MINIO_PUBLIC_ENDPOINT.rstrip('/')}/{quote(MINIO_BUCKET, safe='')}/{quote(object_key, safe='/')}"
    return {
        "id": str(image_id),
        "url": public_url,
        "object_key": object_key,
        "file_size": len(content),
        "alt_text": item["name"],
        "sort_order": 0,
    }


async def seed() -> None:

    if not INVENTORY_JSON_PATH.exists():
        raise FileNotFoundError(f"Could not find {INVENTORY_JSON_PATH}")

    with open(INVENTORY_JSON_PATH, "r", encoding="utf-8") as f:
        items = json.load(f)

    if not isinstance(items, list):
        raise ValueError("inventory.json must contain a JSON array of inventory items")

    items = items[:SEED_LIMIT]
    wait_for_storage()

    engine = create_async_engine(DATABASE_URL)

    inserted, skipped = 0, 0

    now = datetime.utcnow()

    try:
        async with engine.begin() as conn:
            for item in items:
                try:
                    name = item["name"]

                    unit_price = item["price"]

                    available_quantity = item.get(
                        "available_quantity", item.get("quantity", 0)
                    )

                except KeyError:
                    skipped += 1

                    continue

                description = item.get("description")

                is_active = item.get("is_active", True)

                reserved_quantity = item.get("reserved_quantity", 0)

                existing_result = await conn.execute(
                    select(inventory.c.id, inventory.c.sku)
                    .where(
                        func.lower(func.trim(inventory.c.name)) == name.strip().lower()
                    )
                    .limit(1)
                )

                existing = existing_result.one_or_none()

                if existing is not None:
                    sku = existing.sku

                    updated_result = await conn.execute(
                        inventory.update()
                        .where(inventory.c.id == existing.id, inventory.c.sku == sku)
                        .values(
                            name=name,
                            description=description,
                            unit_price=unit_price,
                            available_quantity=available_quantity,
                            is_active=is_active,
                            updated_at=now,
                        )
                        .returning(inventory.c.reserved_quantity, inventory.c.seller_id)
                    )

                    reserved_quantity, seller_id = updated_result.one()

                    inventory_id = existing.id

                    event_type = "inventory.updated"

                else:
                    sequence_value = await conn.scalar(
                        select(sku_sequence.next_value())
                    )

                    sku = (
                        f"CTD-{sequence_value:04d}"
                        if sequence_value < 10000
                        else f"CTD-{sequence_value}"
                    )

                    result = await conn.execute(
                        inventory.insert()
                        .values(
                            name=name,
                            description=description,
                            unit_price=unit_price,
                            sku=sku,
                            available_quantity=available_quantity,
                            reserved_quantity=reserved_quantity,
                            seller_id=None,
                            is_active=is_active,
                            created_at=now,
                            updated_at=now,
                        )
                        .returning(inventory.c.id)
                    )

                    inventory_id = result.scalar_one()

                    seller_id = None

                    event_type = "inventory.created"

                image_id = uuid4()
                image = seed_image(item, sku, image_id)
                await conn.execute(
                    inventory_product_images.insert().values(
                        id=image_id,
                        sku=sku,
                        object_key=image["object_key"],
                        content_type="image/jpeg",
                        file_size=image["file_size"],
                        alt_text=image["alt_text"],
                        sort_order=0,
                        status="ready",
                        created_at=now,
                    )
                )

                payload = {
                    "id": inventory_id,
                    "name": name,
                    "description": description,
                    "unit_price": unit_price,
                    "sku": sku,
                    "available_quantity": available_quantity,
                    "reserved_quantity": reserved_quantity,
                    "seller_id": str(seller_id) if seller_id is not None else None,
                    "images": [
                        {
                            key: image[key]
                            for key in ("id", "url", "alt_text", "sort_order")
                        }
                    ],
                }

                await conn.execute(
                    inventory_outbox_events.insert().values(
                        id=uuid4(),
                        event_type=event_type,
                        aggregate_id=str(inventory_id),
                        payload=payload,
                        status="pending",
                        attempts=0,
                        available_at=now,
                        created_at=now,
                        updated_at=now,
                    )
                )

                inserted += 1

        print(f"Seed complete: {inserted} upserted, {skipped} skipped.")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
