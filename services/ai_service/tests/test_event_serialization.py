import json
import unittest
from decimal import Decimal

from app.core.serialization import serialize_event


class EventSerializationTests(unittest.TestCase):
    def test_nested_order_card_preserves_exact_amounts(self):
        payload = {
            "type": "card",
            "card": {"total": Decimal("9007199254740993.0123"),
                     "items": [{"quantity": 2, "amount": Decimal("0.0001")}]},
        }
        result = json.loads(serialize_event(payload))
        self.assertEqual(result["card"]["total"], "9007199254740993.0123")
        self.assertEqual(result["card"]["items"][0], {"quantity": 2, "amount": "0.0001"})

    def test_interrupt_cards_and_standard_fields(self):
        payload = {"type": "question", "cards": [{"price": Decimal("35.00")}],
                   "message_id": "test-message", "done": False, "error": None}
        result = json.loads(serialize_event(payload))
        self.assertEqual(result, {**payload, "cards": [{"price": "35.00"}]})

    def test_unknown_objects_still_raise(self):
        with self.assertRaises(TypeError):
            serialize_event({"unsupported": object()})
