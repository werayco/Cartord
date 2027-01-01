import unittest
from unittest.mock import AsyncMock, patch
from tests import test_order_detail_flow  # Existing mocked-model setup.
from app.services import agent_tools
from app.nodes import order_flow


class WalletBalanceFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_balance_node_uses_display_amount_and_currency(self):
        with patch.object(order_flow, "get_stream_writer", return_value=lambda _: None), patch.object(
            order_flow, "fetch_wallet_display", new=AsyncMock(return_value={"amount": "71.78", "currency": "USD"})
        ) as fetch:
            result = await order_flow.wallet_balance_node({"user_id": "authenticated-user"})
        fetch.assert_awaited_once_with("authenticated-user", order_flow.call_service)
        self.assertEqual(result.update["messages"][0].content, "Your wallet balance is USD 71.78.")

    async def test_wallet_tool_uses_same_helper(self):
        with patch.object(agent_tools, "get_stream_writer", return_value=lambda _: None), patch.object(
            agent_tools, "fetch_wallet_display", new=AsyncMock(return_value={"amount": "71.78", "currency": "USD"})
        ) as fetch:
            result = await agent_tools.get_wallet_balance.coroutine(user_id="authenticated-user")
        fetch.assert_awaited_once_with("authenticated-user", agent_tools.call_service)
        self.assertEqual(result, {"amount": "71.78", "currency": "USD"})
