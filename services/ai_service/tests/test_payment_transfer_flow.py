"""Agent transfer flow calls payment; it never creates or verifies OTPs locally."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

# Reuse the environment and dependency setup used by graph tests.
from tests import test_order_detail_flow
from app.nodes import rencie_flow as flow


class PaymentTransferFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_pending_transfer_is_confirmed_without_creating_another(self):
        transfer_id = str(uuid4())
        with patch("app.services.agent_tools.call_service", new=AsyncMock(side_effect=[
            {"id": transfer_id, "status": "awaiting_confirmation"},
            {"id": transfer_id, "status": "awaiting_otp"},
        ])) as request:
            result = await flow.request_transfer_otp(self.state)
        self.assertEqual(request.await_count, 2)
        self.assertTrue(request.call_args_list[0].args[1].endswith("/transfers"))
        self.assertTrue(request.call_args_list[1].args[1].endswith(f"/{transfer_id}/confirm"))
        self.assertEqual(result.update["transfer_draft"]["transfer_id"], transfer_id)

    def setUp(self):
        preference = patch.object(flow, "preferred_currency", new=AsyncMock(return_value="NGN"))
        preference.start()
        self.addCleanup(preference.stop)
        self.state = {"user_id": str(uuid4()), "conversation_id": str(uuid4()),
            "transfer_draft": {"idempotency_key": str(uuid4()), "amount": "12.34",
                "transfer_id": str(uuid4()), "recipient": {"id": str(uuid4()),
                    "full_name": "Test Recipient", "email_masked": "t***@e***.com"}}}
        writer = patch.object(flow, "get_stream_writer", return_value=MagicMock())
        writer.start(); self.addCleanup(writer.stop)
        relevance = patch("app.core.utils.is_interrupt_reply_related", new=AsyncMock(return_value=True))
        relevance.start(); self.addCleanup(relevance.stop)

    async def test_start_uses_payment_and_preserves_reference(self):
        transfer_id = str(uuid4())
        with patch("app.services.agent_tools.call_service", new=AsyncMock(return_value={"id": transfer_id, "status": "awaiting_otp"})) as request:
            result = await flow.request_transfer_otp(self.state)
        self.assertEqual(result.goto, "confirm_transfer")
        self.assertEqual(result.update["transfer_draft"]["transfer_id"], transfer_id)
        args = request.call_args
        self.assertEqual(args.args[0], "POST")
        self.assertTrue(args.args[1].endswith("/api/v1/wallets/transfers"))
        self.assertEqual(args.args[3], "transfers:write")
        self.assertNotIn("otp", args.kwargs["json"])
        self.assertEqual(args.kwargs["json"]["recipient_name"], "Test Recipient")
        self.assertEqual(args.kwargs["json"]["idempotency_key"], self.state["transfer_draft"]["idempotency_key"])

    async def test_verify_and_resend_use_payment(self):
        for answer, suffix in (("123456", "/verify-otp"), ("resend", "/resend-otp"), ("cancel", "/cancel")):
            with self.subTest(answer=answer), patch.object(flow, "interrupt", return_value=answer) as prompt, patch(
                "app.services.agent_tools.call_service", new=AsyncMock(return_value={"status": "processing"})
            ) as request:
                await flow.confirm_transfer(self.state)
                self.assertTrue(request.call_args.args[1].endswith(suffix))
                actions = next(card for card in prompt.call_args.args[0]["cards"] if card["kind"] == "otp_actions")
                self.assertEqual(actions["actions"], [
                    {"label": "Cancel", "value": "cancel"},
                    {"label": "Resend OTP", "value": "resend"},
                ])

    async def test_failed_verification_keeps_existing_transfer(self):
        with patch.object(flow, "interrupt", return_value="123456"), patch(
            "app.services.agent_tools.call_service", new=AsyncMock(return_value={"error": True, "status": 503})
        ):
            result = await flow.confirm_transfer(self.state)
        self.assertEqual(result.goto, "confirm_transfer")
        self.assertEqual(result.update["transfer_draft"]["transfer_id"], self.state["transfer_draft"]["transfer_id"])

    async def test_natural_language_otp_submits_only_the_code(self):
        for answer in ("012345", "the otp is 012345", "My code: 012345.",
                       "Here is my verification code: 012345"):
            with self.subTest(answer=answer), patch.object(flow, "interrupt", return_value=answer), patch(
                "app.services.agent_tools.call_service", new=AsyncMock(return_value={"status": "processing"})
            ) as request:
                await flow.confirm_transfer(self.state)
                self.assertTrue(request.call_args.args[1].endswith("/verify-otp"))
                self.assertEqual(request.call_args.kwargs["json"], {"otp": "012345"})

    async def test_ambiguous_or_invalid_code_does_not_submit(self):
        for answer in ("12345", "1234567", "the otp is 123456 or 654321",
                       "don't send 123456", "send 123456 to someone else"):
            with self.subTest(answer=answer), patch.object(flow, "interrupt", return_value=answer), patch(
                "app.services.agent_tools.call_service", new=AsyncMock()
            ) as request:
                result = await flow.confirm_transfer(self.state)
                request.assert_not_awaited()
                self.assertEqual(result.goto, "confirm_transfer")

    async def test_recipient_lookup_uses_auth(self):
        self.state["transfer_draft"] = {"recipient_query": "test"}
        with patch.object(flow, "call_service", new=AsyncMock(return_value={"response": [
            {"id": str(uuid4()), "name": "Test", "email": "test@example.com"}]})) as request:
            await flow.validate_recipient(self.state)
        self.assertTrue(request.call_args.args[1].endswith("/api/v1/auth/buyer/recipients"))
        self.assertEqual(request.call_args.args[3], "users:read")
