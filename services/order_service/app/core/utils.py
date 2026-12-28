import asyncio
import json

import aiohttp

from fastapi import Depends, HTTPException

from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from jose import JWTError, jwt

from app.core.config import settings

from app.core.logging import logger

from app.services.circuit_breaker import breaker as inventory_breaker


bearer_scheme = HTTPBearer()


async def get_current_user(
    token: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:

    credentials_exception = HTTPException(
        status_code=401, detail="Invalid or expired token"
    )

    try:
        payload = jwt.decode(
            token.credentials, settings.JWT_PRIVATE_KEY, algorithms=["HS256"]
        )

        if payload.get("type") != "access":
            raise credentials_exception

        return {
            "id": payload["sub"],
            "email": payload.get("email"),
            "access_token": token.credentials,
            "role": payload.get("role"),
        }

    except (JWTError, KeyError):
        raise credentials_exception


async def get_admin_user(current_user: dict = Depends(get_current_user)) -> dict:

    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    return current_user


@inventory_breaker
async def update_inventory(sku: str, reserved_quantity: int) -> dict:

    url = f"{settings.INVENTORY_BASE_URL}/inventory/reserve"

    headers = {"SHARED_API_KEY": settings.SERVICE_SHARED_KEY}

    async with aiohttp.ClientSession() as session:
        logger.info("Making request to inventory service for reserving stock")

        async with session.patch(
            url,
            json={"sku": sku, "reserved_quantity": reserved_quantity},
            headers=headers,
        ) as response:
            if response.status >= 400:
                try:
                    error_body = await response.json()

                except (aiohttp.ContentTypeError, json.JSONDecodeError):
                    detail = response.reason

                else:
                    detail = (
                        error_body.get("detail", response.reason)
                        if isinstance(error_body, dict)
                        else response.reason
                    )

                raise HTTPException(status_code=response.status, detail=detail)

            response_json = await response.json()

            logger.info(f"Response from inventory reservation is {response_json}")

            return response_json


@inventory_breaker
async def commit_inventory(sku: str, quantity: int) -> dict:

    url = f"{settings.INVENTORY_BASE_URL}/inventory/commit"

    headers = {"SHARED_API_KEY": settings.SERVICE_SHARED_KEY}

    async with aiohttp.ClientSession() as session:
        logger.info("Recording a completed sale with the inventory service")

        async with session.patch(
            url,
            json={"sku": sku, "quantity": quantity},
            headers=headers,
        ) as response:
            if response.status >= 400:
                try:
                    error_body = await response.json()

                except (aiohttp.ContentTypeError, json.JSONDecodeError):
                    detail = response.reason

                else:
                    detail = (
                        error_body.get("detail", response.reason)
                        if isinstance(error_body, dict)
                        else response.reason
                    )

                raise HTTPException(status_code=response.status, detail=detail)

            return await response.json()


def seralize_to_json(data):

    try:
        return json.dumps(data).encode("utf-8")

    except (TypeError, ValueError) as e:
        raise ValueError(f"Data serialization error: {e}")


async def get_customer_name(current_user: dict) -> str:
    """Resolve the authenticated buyer's name before creating an order."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        try:
            async with session.get(
                f"{settings.AUTH_BASE_URL.rstrip('/')}/api/v1/auth/buyer/me",
                headers={"Authorization": f"Bearer {current_user['access_token']}"},
            ) as response:
                if response.status != 200:
                    raise HTTPException(status_code=503, detail="Unable to retrieve buyer details")
                profile = await response.json()
                name = str(profile.get("name") or "").strip()
                if not name:
                    raise HTTPException(status_code=503, detail="Buyer name is unavailable")
                return name
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            raise HTTPException(status_code=503, detail="Unable to retrieve buyer details") from exc
