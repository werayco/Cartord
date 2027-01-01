import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from tests import test_order_detail_flow
from langchain_core.messages import HumanMessage
from pydantic import ValidationError
from app.core.schemas import IntentClassification, TransferSlots
from app.nodes import intent_classifier, rencie_flow, order_flow


class CurrencyIntentTests(unittest.IsolatedAsyncioTestCase):
    async def classify(self, result):
        with patch.object(intent_classifier, "get_chat_model", return_value=MagicMock()), patch.object(
            intent_classifier, "ainvoke_with_metrics", new=AsyncMock(return_value=result)
        ), patch.object(intent_classifier, "preferred_currency", new=AsyncMock(return_value="USD")) as preference:
            command = await intent_classifier.classify_intent(
                {"user_id": str(uuid4()), "messages": [HumanMessage(content="Send money")]}, {})
        return command, preference

    async def test_omitted_currency_uses_preference_for_orders_and_transfers(self):
        for intent, key in [("transfer_money", "transfer_draft"), ("place_order", "order_draft")]:
            result, preference = await self.classify(IntentClassification(intent=intent, amount="0.50"))
            self.assertEqual(result.update[key]["currency"], "USD")
            preference.assert_awaited_once()

    async def test_explicit_ngn_overrides_usd_preference(self):
        result, preference = await self.classify(IntentClassification(
            intent="transfer_money", amount="0.50", currency="NGN", currency_explicit=True))
        self.assertEqual(result.update["transfer_draft"]["currency"], "NGN")
        self.assertEqual(result.update["transfer_draft"]["amount"], "0.50")
        preference.assert_not_awaited()

    def test_currency_enum_and_decimal_amount(self):
        for schema in (IntentClassification, TransferSlots):
            kwargs = {"intent": "transfer_money"} if schema is IntentClassification else {}
            self.assertEqual(schema(**kwargs, amount="0.50", currency="USD").amount, Decimal("0.50"))
            with self.assertRaises(ValidationError):
                schema(**kwargs, currency="EUR")

    async def test_usd_transfer_passes_currency_and_uses_server_ngn_quote(self):
        state = {"user_id": str(uuid4()), "conversation_id": str(uuid4()), "transfer_draft": {
            "amount": "0.50", "currency": "USD", "recipient": {"id": str(uuid4()), "full_name": "Test"}}}
        with patch.object(rencie_flow, "get_stream_writer", return_value=MagicMock()), patch.object(
            rencie_flow, "payment_transfer", new=AsyncMock(side_effect=[
                {"id": "transfer", "status": "awaiting_confirmation", "currency": "USD", "amount": "0.50", "amount_ngn": "696.59"},
                {"id": "transfer", "status": "awaiting_otp"},
            ])
        ) as request:
            result = await rencie_flow.request_transfer_otp(state)
        self.assertEqual(request.call_args_list[0].kwargs["payload"]["currency"], "USD")
        self.assertEqual(result.update["transfer_draft"]["amount_ngn"], "696.59")
        self.assertEqual(result.update["transfer_draft"]["amount"], "0.50")

    async def test_invalid_amount_is_not_silently_rounded_or_made_positive(self):
        for amount in ("-0.50", "0.501", "NaN"):
            with patch.object(rencie_flow, "get_stream_writer", return_value=MagicMock()):
                result = await rencie_flow.check_transfer_wallet({"transfer_draft": {"amount": amount, "currency": "USD"}})
            self.assertEqual(result.goto, "collect_transfer_details")

    async def test_order_card_uses_requested_currency_and_preserves_ngn(self):
        state = {"user_id": str(uuid4()), "order_draft": {"sku": "A", "quantity": 1,
                 "price": "8.04", "total": "8.04", "currency": "USD"}}
        with patch.object(order_flow, "get_stream_writer", return_value=MagicMock()), patch.object(
            order_flow, "display_rate", new=AsyncMock(return_value=("USD", Decimal("1393.1858")))
        ) as rate, patch.object(order_flow, "interrupt", return_value="no") as interrupt, patch.object(
            order_flow, "guard_interrupt_reply", new=AsyncMock(return_value=None)
        ):
            await order_flow.confirm_order(state)
        rate.assert_awaited_once_with(state["user_id"], order_flow.call_service, "USD")
        card = interrupt.call_args.args[0]["cards"][0]
        self.assertEqual(card["display_total"], "0.0058")
        self.assertEqual(card["total"], "8.04")
