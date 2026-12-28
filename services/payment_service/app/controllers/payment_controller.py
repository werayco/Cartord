from fastapi import status

from fastapi.exceptions import HTTPException

from sqlalchemy import select

from datetime import datetime, timedelta, timezone

import hashlib
from decimal import Decimal


from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError


from app.core.logging import logger

from app.core.schemas import PaymentStatus, Roles

from app.models import (
    OutboxEvent,
    Payment,
    SellerWallet,
    UserWallet,
    Transfer,
)


class PaymentProcessorController:
    @staticmethod
    async def process_transfer_request(event: dict, db: AsyncSession):

        existing = (
            await db.execute(
                select(Transfer).where(
                    Transfer.idempotency_key == event["idempotency_key"]
                )
            )
        ).scalar_one_or_none()

        if existing:
            return

        otp = event.get("otp")
        if not otp or not str(otp).isdigit() or len(str(otp)) != 6:
            raise ValueError("transfer.initiate.requested requires a valid OTP")
        otp = str(otp)
        amount = Decimal(str(event["amount"]))
        if not amount.is_finite() or amount <= 0 or amount > 1000000: # issue #1: arbitrary upper limit for transfer amount
            raise ValueError("Invalid transfer amount")
        if str(event["sender_id"]) == str(event["recipient_id"]):
            raise ValueError("Self transfers are not allowed")

        transfer = Transfer(
            id=event["transfer_id"],
            idempotency_key=event["idempotency_key"],
            sender_id=event["sender_id"],
            recipient_id=event["recipient_id"],
            amount=amount,
            status="pending",
            otp_hash=hashlib.sha256(otp.encode()).hexdigest(),
            otp_expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        db.add(transfer)
        await db.commit()

    @staticmethod
    async def process_transfer_confirmation(event: dict, db: AsyncSession):
        transfer = (
            await db.execute(
                select(Transfer)
                .where(Transfer.id == event["transfer_id"])
                .with_for_update()
            )
        ).scalar_one_or_none()

        if not transfer or transfer.status != "pending":
            return
        if str(event.get("sender_id")) != str(transfer.sender_id):
            raise ValueError("Transfer sender mismatch")

        if (
            not transfer.otp_expires_at
            or transfer.otp_expires_at < datetime.now(timezone.utc)
            or hashlib.sha256(event["otp"].encode()).hexdigest() != transfer.otp_hash
        ):
            transfer.status = "failed"
            db.add(OutboxEvent(event_type="transfer.failed", aggregate_id=str(transfer.id), payload={"transfer_id": str(transfer.id), "conversation_id": event.get("conversation_id"), "reason": "OTP invalid or expired"}))
            await db.commit()
            return

        sender = (
            await db.execute(
                select(UserWallet)
                .where(UserWallet.customer_id == transfer.sender_id)
                .with_for_update()
            )
        ).scalar_one_or_none()

        recipient = (
            await db.execute(
                select(UserWallet)
                .where(UserWallet.customer_id == transfer.recipient_id)
                .with_for_update()
            )
        ).scalar_one_or_none()

        if not sender or not recipient or sender.current_balance < transfer.amount:
            transfer.status = "failed"

            db.add(
                OutboxEvent(
                    event_type="transfer.failed",
                    aggregate_id=str(transfer.id),
                    payload={
                        "transfer_id": str(transfer.id),
                        "conversation_id": event.get("conversation_id"),
                        "reason": "Insufficient funds or wallet unavailable. No money was moved.",
                    },
                )
            )

            await db.commit()

            return

        sender.current_balance -= transfer.amount

        recipient.current_balance += transfer.amount

        transfer.status = "completed"

        db.add(
            OutboxEvent(
                event_type="transfer.completed",
                aggregate_id=str(transfer.id),
                payload={
                    "transfer_id": str(transfer.id),
                    "conversation_id": event.get("conversation_id"),
                    "sender_id": str(transfer.sender_id),
                    "recipient_id": str(transfer.recipient_id),
                    "amount": str(transfer.amount),
                    "reference": str(transfer.id),
                },
            )
        )

        await db.commit()

    @staticmethod
    async def create_buyer_wallet_from_event(event: dict, db: AsyncSession):

        customer_id = event.get("customer_id")

        if not customer_id:
            logger.error(
                f"Malformed buyer.registered event, missing customer_id: {event}"
            )

            return

        existing = (
            await db.execute(
                select(UserWallet).where(UserWallet.customer_id == customer_id)
            )
        ).scalar_one_or_none()

        if existing:
            logger.info(f"Buyer wallet for {customer_id} already exists, skipping")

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

        seller_id = event.get("customer_id")

        if not seller_id:
            logger.error(
                f"Malformed seller.registered event, missing customer_id: {event}"
            )

            return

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
                        "subtotal": float(subtotal),
                        "status": status.value,
                        "email": email,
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

            return wallets

        except Exception as e:
            logger.error(f"Error retrieving seller wallets: {e}")

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error retrieving seller wallets",
            )

    @staticmethod
    async def get_buyer_wallet(db: AsyncSession, current_user: dict):

        if current_user["role"] != Roles.BUYER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        try:
            result = await db.execute(
                select(UserWallet).where(UserWallet.customer_id == current_user["id"])
            )

            wallets = result.scalar_one_or_none()

            # Wallet creation is normally handled asynchronously from the
            # buyer.registered event.  A registration can complete before
            # Debezium/payment has caught up, though, so do not return None
            # (which makes FastAPI raise ResponseValidationError).  Creating
            # the row here is idempotent and also repairs accounts whose
            # registration event was missed.
            if wallets is None:
                wallets = UserWallet(customer_id=current_user["id"])
                db.add(wallets)
                try:
                    await db.commit()
                    await db.refresh(wallets)
                except IntegrityError:
                    # Another request/event created it concurrently.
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

            return wallets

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
