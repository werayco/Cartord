from fastapi import status
from fastapi.exceptions import HTTPException
from sqlalchemy import select
from decimal import Decimal
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from app.core.logging import logger
from app.core.config import settings
from app.services.exchange_rates import wallet_display
from app.core.schemas import PaymentStatus, Roles
from app.models import (
    OutboxEvent,
    Payment,
    SellerWallet,
    UserWallet,
    Transfer,
)


from app.controllers.transfer_controller import TransferController


def registration_wallet_owner(event: dict) -> UUID:
    if not isinstance(event, dict):
        raise ValueError("Registration event must be an object")
    identifiers = [event[key] for key in ("customer_id", "user_id") if event.get(key)]
    if not identifiers:
        raise ValueError("Registration event is missing its account ID")
    try:
        owners = {UUID(str(value)) for value in identifiers}
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Registration event has an invalid account ID") from error
    if len(owners) != 1:
        raise ValueError("Registration event has conflicting account IDs")
    return owners.pop()


def transfer_details(transfers):
    return [{
        "id": str(transfer.id),
        "status": transfer.status,
        "amount": str(transfer.amount),
        "recipient_name": transfer.recipient_name,
        "created_at": transfer.created_at.isoformat(),
    } for transfer in transfers]


class PaymentProcessorController(TransferController):
    @staticmethod
    async def get_payment_status(payment_id: UUID, db: AsyncSession, current_user: dict):
        payment = (await db.execute(select(Payment).where(
            Payment.id == payment_id,
            Payment.customer_id == current_user["id"],
        ))).scalar_one_or_none()
        if payment is None:
            raise HTTPException(status_code=404, detail="Payment not found")
        return {
            "payment_id": str(payment.id),
            "order_id": str(payment.order_id),
            "status": payment.status.value,
            "amount": str(payment.subtotal),
            "created_at": payment.created_at.isoformat(),
        }

    @staticmethod
    async def get_transfer_history(db: AsyncSession, current_user: dict, limit: int = 20, offset: int = 0):
        transfers = (await db.execute(
            select(Transfer)
            .where(Transfer.sender_id == current_user["id"])
            .order_by(Transfer.created_at.desc(), Transfer.id.desc())
            .offset(offset)
            .limit(limit + 1)
        )).scalars().all()
        return {
            "transfers": transfer_details(transfers[:limit]),
            "limit": limit,
            "offset": offset,
            "has_more": len(transfers) > limit,
        }

    @staticmethod
    async def get_transfer_status(transfer_id: UUID, db: AsyncSession, current_user: dict):
        transfer = (await db.execute(select(Transfer).where(
            Transfer.id == transfer_id,
            Transfer.sender_id == current_user["id"],
        ))).scalar_one_or_none()
        if transfer is None:
            raise HTTPException(status_code=404, detail="Transfer not found")
        return transfer_details([transfer])[0]

    @staticmethod
    async def create_buyer_wallet_from_event(event: dict, db: AsyncSession):

        customer_id = registration_wallet_owner(event)

        existing = (
            await db.execute(
                select(UserWallet).where(UserWallet.customer_id == customer_id)
            )
        ).scalar_one_or_none()

        if existing:
            return

        try:
            db.add(UserWallet(customer_id=customer_id))

            await db.commit()

            logger.info(f"Buyer wallet created for {customer_id}")

        except Exception:
            await db.rollback()

            raise

    @staticmethod
    async def create_seller_wallet_from_event(event: dict, db: AsyncSession):

        seller_id = registration_wallet_owner(event)

        existing = (
            await db.execute(
                select(SellerWallet).where(SellerWallet.seller_id == seller_id)
            )
        ).scalar_one_or_none()

        if existing:
            logger.info(f"Seller wallet for {seller_id} already exists, skipping")

            return

        try:
            db.add(SellerWallet(seller_id=seller_id))

            await db.commit()

            logger.info(f"Seller wallet created for {seller_id}")

        except Exception:
            await db.rollback()

            raise

    @staticmethod
    async def process_payment(order_event: dict, db: AsyncSession):

        order_id = order_event.get("order_id")

        sku = order_event.get("sku")

        quantity = order_event.get("quantity")

        customer_id = order_event.get("customer_id")

        unit_price = order_event.get("unit_price")

        email = order_event.get("email")

        seller_id = order_event.get("seller_id")

        if None in (order_id, customer_id, email) or (not order_event.get("order_items") and None in (sku, quantity, unit_price)):
            logger.error(
                f"Malformed order event, missing required fields: {order_event}"
            )

            return

        existing = (
            await db.execute(select(Payment).where(Payment.order_id == order_id))
        ).scalar_one_or_none()

        if existing:
            logger.info(f"Payment for order {order_id} already processed, skipping")

            return

        try:
            items = order_event.get("order_items") or [{
                "sku": sku, "item_quantity": quantity,
                "item_amount": str(Decimal(str(unit_price)) * quantity),
                "seller_id": seller_id,
            }]
            items = [{**item, "item_amount": str(Decimal(str(item["item_amount"])))} for item in items]
            subtotal = sum((Decimal(str(item["item_amount"])) for item in items), Decimal("0"))
            if not subtotal.is_finite() or subtotal <= 0 or any(
                Decimal(str(item["item_amount"])) <= 0 or item["item_quantity"] <= 0 for item in items
            ):
                raise ValueError("Order amounts and quantities must be positive")
            seller_totals = {}
            for item in items:
                if item.get("seller_id"):
                    key = str(item["seller_id"])
                    seller_totals[key] = seller_totals.get(key, Decimal("0")) + Decimal(str(item["item_amount"]))

            wallet = (
                await db.execute(
                    select(UserWallet)
                    .where(UserWallet.customer_id == customer_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()

            if wallet and wallet.current_balance >= subtotal:
                wallet.current_balance -= subtotal

                status = PaymentStatus.SUCCEEDED

                event_type = "payment.succeeded"

                logger.info(f"Payment for order {order_id} is successful.")

                # Lock seller wallets in a stable order for multi-seller checkouts.
                for recipient in sorted(seller_totals):
                    await PaymentProcessorController.increase_seller_wallet(
                        recipient, seller_totals[recipient], db
                    )

            else:
                status = PaymentStatus.FAILED

                event_type = "payment.failed"

                logger.error(
                    f"Payment for order {order_id} failed: insufficient balance."
                )

            payment = Payment(
                **({"id": UUID(order_event["payment_id"])} if order_event.get("payment_id") else {}),
                customer_id=customer_id,
                order_id=order_id,
                sku=sku,
                subtotal=subtotal,
                status=status,
            )

            db.add(payment)

            await db.flush()

            db.add(
                OutboxEvent(
                    event_type=event_type,
                    aggregate_id=str(payment.id),
                    payload={
                        "payment_id": str(payment.id),
                        "order_id": order_id,
                        "customer_id": customer_id,
                        "subtotal": str(subtotal),
                        "status": status.value,
                        "email": email,
                        "customer_name": order_event.get("customer_name"),
                        "order_items": items,
                        "seller_id": seller_id,
                    },
                )
            )

            await db.commit()

        except Exception as e:
            await db.rollback()

            logger.error(
                f"Unexpected error processing payment for order {order_id}: {e}"
            )

            try:
                db.add(
                    OutboxEvent(
                        event_type="order.failed",
                        aggregate_id=order_id,
                        payload={
                            "order_id": order_id,
                            "customer_id": customer_id,
                            "reason": str(e),
                            "seller_id": seller_id,
                        },
                    )
                )

                await db.commit()

                logger.info(f"Published order.failed for order {order_id}")

            except Exception as publish_err:
                await db.rollback()

                logger.critical(
                    f"Failed to publish order.failed for order {order_id}: {publish_err}"
                )

            raise

    @staticmethod
    async def get_seller_wallet(db: AsyncSession, current_user: dict):

        if current_user["role"] != Roles.SELLER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        try:
            result = await db.execute(
                select(SellerWallet).where(SellerWallet.seller_id == current_user["id"])
            )

            wallets = result.scalar_one_or_none()

            if wallets is None:
                wallets = SellerWallet(seller_id=current_user["id"])
                db.add(wallets)
                try:
                    await db.commit()
                    await db.refresh(wallets)
                except IntegrityError:
                    await db.rollback()
                    wallets = (
                        await db.execute(
                            select(SellerWallet).where(
                                SellerWallet.seller_id == current_user["id"]
                            )
                        )
                    ).scalar_one_or_none()
                    if wallets is None:
                        raise

            return wallets

        except Exception as e:
            logger.error(f"Error retrieving seller wallets: {e}")

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error retrieving seller wallets",
            )

    @staticmethod
    async def get_buyer_wallet(db: AsyncSession, current_user: dict, display_currency: str = "NGN"):
        if current_user["role"] != Roles.BUYER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        try:
            result = await db.execute(
                select(UserWallet).where(UserWallet.customer_id == current_user["id"])
            )

            wallets = result.scalar_one_or_none()
            if wallets is None:
                wallets = UserWallet(customer_id=current_user["id"])
                db.add(wallets)
                try:
                    await db.commit()
                    await db.refresh(wallets)
                except IntegrityError:
                    await db.rollback()
                    wallets = (
                        await db.execute(
                            select(UserWallet).where(
                                UserWallet.customer_id == current_user["id"]
                            )
                        )
                    ).scalar_one_or_none()
                    if wallets is None:
                        raise

            return {"initial_amount": wallets.initial_amount, "current_balance": wallets.current_balance,
                    "currency": "NGN", "display": await wallet_display(
                        db, wallets.current_balance, display_currency, settings.EXCHANGE_RATE_MAX_AGE_HOURS)}

        except Exception as e:
            logger.error(f"Error retrieving buyer wallets: {e}")

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error retrieving buyer wallets",
            )

    @staticmethod
    async def increase_seller_wallet(seller_id: str, amount, db: AsyncSession):

        wallet = (
            await db.execute(
                select(SellerWallet)
                .where(SellerWallet.seller_id == seller_id)
                .with_for_update()
            )
        ).scalar_one_or_none()

        if not wallet:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Seller wallet not found"
            )

        wallet.current_balance += amount

        return wallet
