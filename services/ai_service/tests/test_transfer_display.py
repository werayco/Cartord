import json
import unittest
from unittest.mock import AsyncMock, patch
from tests import test_order_detail_flow  # Environment defaults.
from langchain_core.messages import ToolMessage
from app.nodes import customer_agent
from app.services import agent_tools
from app.services.transfer_display import transfer_status_text


class TransferDisplayTests(unittest.IsolatedAsyncioTestCase):
    def details(self):
        return {"id": "6c59dc83-101c-40e7-a3c3-1e286649eb69", "status": "completed",
                "amount": "100.00", "recipient_name": "Ada Example",
                "created_at": "2026-12-28T07:00:00+00:00", "recipient_id": "private-recipient-id"}

    def test_name_amount_and_local_creation_time_without_recipient_id(self):
        result = transfer_status_text(self.details())
        for expected in ("Ada Example", "₦100.00", "28 Dec 2026, 08:00:00 AM WAT", "Completed"):
            self.assertIn(expected, result)
        self.assertNotIn("private-recipient-id", result)
        self.assertNotIn("Recipient ID", result)

    def test_unavailable_fields_do_not_fall_back_to_ids_or_invent_values(self):
        result = transfer_status_text({**self.details(), "recipient_name": None, "amount": "NaN", "created_at": None})
        for expected in ("Recipient: Unavailable", "Amount: Unavailable", "Created: Unavailable"):
            self.assertIn(expected, result)
        self.assertNotIn("private-recipient-id", result)

    async def test_tool_excludes_recipient_identity(self):
        with patch.object(agent_tools, "call_service", new=AsyncMock(return_value=self.details())):
            result = await agent_tools.get_transfer_status.ainvoke({"user_id": "sender", "query": self.details()["id"]})
        self.assertNotIn("recipient_id", result)
        self.assertEqual(result["recipient_name"], "Ada Example")

    async def test_status_reply_is_rendered_without_model(self):
        with patch.object(customer_agent, "get_chat_model") as model:
            result = await customer_agent.Agent({"messages": [ToolMessage(
                name="get_transfer_status", tool_call_id="lookup", content=json.dumps(self.details())
            )]}, {})
        model.assert_not_called()
        self.assertIn("Ada Example", result["messages"][0].content)
        self.assertNotIn("private-recipient-id", result["messages"][0].content)
