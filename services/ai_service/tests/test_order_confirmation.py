import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from tests import test_order_detail_flow
from app.nodes import order_flow


class OrderConfirmationTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_shows_both_ids_without_claiming_payment_success(self):
        state = {"user_id": "buyer", "order_draft": {
            "sku": "A", "quantity": 4, "product_name": "Shoes",
        }}
        with patch.object(order_flow, "get_stream_writer", return_value=MagicMock()), patch.object(
            order_flow, "call_service", new=AsyncMock(return_value=[{
                "order_id": "order-reference", "payment_id": "payment-reference", "status": "created",
            }]),
        ):
            result = await order_flow.place_order_node(state)
        message = result.update["messages"][0].content
        self.assertIn("Order ID: order-reference", message)
        self.assertIn("Payment ID: payment-reference", message)
        self.assertIn("Payment is processing", message)
