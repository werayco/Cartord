"""Run from services/order_service: python -m unittest tests.test_cart_checkout."""
import os
import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

for key, value in {
    "ORDER_DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
    "KAFKA_CLIENT_ID": "test", "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
    "JWT_PRIVATE_KEY": "test", "SERVICE_SHARED_KEY": "test", "REDIS_HOST": "localhost",
}.items():
    os.environ.setdefault(key, value)

from fastapi import HTTPException
from app.controllers.order_controller import OrderController
from app.core.schemas import OrderPayload, OrderStatus, OrderResponse
from app.models.order import Order
from app.models.outbox import OutboxEvent


class CheckoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_buyer_name_comes_from_authenticated_profile(self):
        from app.core.utils import get_customer_name
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"name": "Ray"})
        request = MagicMock()
        request.__aenter__ = AsyncMock(return_value=response)
        request.__aexit__ = AsyncMock(return_value=False)
        session = MagicMock()
        session.get.return_value = request
        client = MagicMock()
        client.__aenter__ = AsyncMock(return_value=session)
        client.__aexit__ = AsyncMock(return_value=False)
        with patch("app.core.utils.aiohttp.ClientSession", return_value=client):
            name = await get_customer_name({"access_token": "test-token"})
        self.assertEqual(name, "Ray")
        self.assertEqual(session.get.call_args.kwargs["headers"], {"Authorization": "Bearer test-token"})

    def setUp(self):
        self.db = MagicMock()
        self.db.commit = AsyncMock()
        self.db.rollback = AsyncMock()
        self.added = []
        self.db.add.side_effect = self.added.append
        async def flush():
            for row in self.added:
                if isinstance(row, Order):
                    row.id = uuid4()
        self.db.flush = AsyncMock(side_effect=flush)
        self.user = str(uuid4())
        self.seller = str(uuid4())

    def reservation(self, name, price):
        return {"status": "successful", "item_name": name, "unit_price": price, "seller_id": self.seller}

    async def test_multiple_products_create_one_order_and_one_event(self):
        payload = [OrderPayload(sku="A", quantity=2), OrderPayload(sku="B", quantity=3)]
        with patch("app.controllers.order_controller.update_inventory", new=AsyncMock(side_effect=[
            self.reservation("Shirt", "12.35"), self.reservation("Shoes", "20.10")
        ])):
            result = await OrderController.create_orders(payload, self.user, "test@example.com", self.db, "Ray")
        orders = [row for row in self.added if isinstance(row, Order)]
        events = [row for row in self.added if isinstance(row, OutboxEvent)]
        self.assertEqual((len(orders), len(events), len(result)), (1, 1, 1))
        self.assertEqual(events[0].aggregate_id, result[0]["order_id"])
        self.assertEqual(events[0].payload["customer_name"], "Ray")
        self.assertEqual(events[0].payload["payment_id"], result[0]["payment_id"])
        self.assertEqual(OrderResponse(**result[0]).payment_id, result[0]["payment_id"])
        UUID(result[0]["payment_id"])
        self.assertEqual(orders[0].total_amount, Decimal("85.00"))
        self.assertEqual(result[0]["order_items"][0]["item_name"], "Shirt")
        self.assertEqual(result[0]["order_items"][1]["item_amount"], "60.30")
        self.assertEqual(OrderResponse(**result[0]).quantity, 5)
        self.db.commit.assert_awaited_once()

    async def test_later_reservation_failure_releases_earlier_stock(self):
        reserve = AsyncMock(side_effect=[self.reservation("Shirt", "10"), HTTPException(409, "Sold out"), {}])
        with patch("app.controllers.order_controller.update_inventory", new=reserve):
            with self.assertRaises(HTTPException):
                await OrderController.create_orders([OrderPayload(sku="A", quantity=2), OrderPayload(sku="B", quantity=1)], self.user, "x", self.db)
        self.assertEqual(reserve.await_args_list[-1].kwargs, {"sku": "A", "reserved_quantity": -2})
        self.db.commit.assert_not_awaited()
        self.assertEqual(self.added, [])

    async def test_duplicate_skus_reserve_once(self):
        reserve = AsyncMock(return_value=self.reservation("Shirt", "10"))
        with patch("app.controllers.order_controller.update_inventory", new=reserve):
            result = await OrderController.create_orders([OrderPayload(sku="A", quantity=2), OrderPayload(sku="A", quantity=1)], self.user, "x", self.db)
        reserve.assert_awaited_once_with(sku="A", reserved_quantity=3)
        self.assertEqual(len(result[0]["order_items"]), 1)

    async def test_empty_cart_rejected(self):
        with self.assertRaises(HTTPException):
            await OrderController.create_orders([], self.user, "x", self.db)
        self.db.commit.assert_not_awaited()

    async def test_failed_checkout_releases_every_item(self):
        order = Order(id=uuid4(), status=OrderStatus.PENDING, order_items=[
            {"sku": "A", "item_quantity": 2}, {"sku": "B", "item_quantity": 3}
        ])
        self.db.get = AsyncMock(return_value=order)
        release = AsyncMock()
        with patch("app.controllers.order_controller.update_inventory", new=release):
            await OrderController.fail_order({"order_id": str(order.id)}, self.db)
        self.assertEqual(release.await_count, 2)
        self.assertEqual(order.status, OrderStatus.CANCELLED)

    async def test_confirmed_checkout_commits_every_item(self):
        order = Order(id=uuid4(), status=OrderStatus.PENDING, order_items=[
            {"sku": "A", "item_quantity": 2}, {"sku": "B", "item_quantity": 3}
        ])
        self.db.get = AsyncMock(return_value=order)
        commit = AsyncMock()
        with patch("app.controllers.order_controller.commit_inventory", new=commit):
            await OrderController.confirm_order({"order_id": str(order.id)}, self.db)
        self.assertEqual(commit.await_count, 2)
        self.assertEqual(order.status, OrderStatus.CONFIRMED)

    async def test_database_failure_releases_all_reserved_stock(self):
        reserve = AsyncMock(side_effect=[self.reservation("A", "1"), self.reservation("B", "2"), {}, {}])
        self.db.flush.side_effect = RuntimeError("database unavailable")
        with patch("app.controllers.order_controller.update_inventory", new=reserve):
            with self.assertRaisesRegex(RuntimeError, "database unavailable"):
                await OrderController.create_orders([OrderPayload(sku="A", quantity=1), OrderPayload(sku="B", quantity=2)], self.user, "x", self.db)
        self.assertEqual([call.kwargs["reserved_quantity"] for call in reserve.await_args_list], [1, 2, -2, -1])
        self.db.commit.assert_not_awaited()

    async def test_order_lookup_requires_ownership(self):
        from app.routers.orders import get_order
        order = Order(id=uuid4(), customer_id=uuid4())
        self.db.get = AsyncMock(return_value=order)
        with self.assertRaises(HTTPException) as caught:
            await get_order(order.id, {"id": self.user}, self.db)
        self.assertEqual(caught.exception.status_code, 404)

    async def test_owner_retrieves_all_items_by_shared_order_id(self):
        from app.routers.orders import get_order
        order = Order(id=uuid4(), customer_id=UUID(self.user), quantity=3, status=OrderStatus.PENDING,
                      order_items=[{"sku": "A", "item_name": "Shirt", "item_quantity": 1, "item_amount": 10},
                                   {"sku": "B", "item_name": "Shoes", "item_quantity": 2, "item_amount": 20}])
        self.db.get = AsyncMock(return_value=order)
        result = await get_order(order.id, {"id": self.user}, self.db)
        self.assertEqual(result["id"], str(order.id))
        self.assertEqual(len(result["order_items"]), 2)
        self.assertEqual(result["total_amount"], "30")
