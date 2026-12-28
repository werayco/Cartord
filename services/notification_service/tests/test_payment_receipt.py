import unittest

from app.core.utils import payment_receipt_details


class ReceiptTests(unittest.TestCase):
    def test_name_and_all_items_are_escaped_and_line_totals_preserved(self):
        greeting, body = payment_receipt_details({
            "customer_name": "Ray <script>",
            "order_items": [
                {"item_name": "Shirt & Tie", "item_quantity": 3, "item_amount": 37.05},
                {"item_name": "Shoes", "item_quantity": 2, "item_amount": 40},
            ],
        })
        self.assertEqual(greeting, "Dear Ray &lt;script&gt;,")
        self.assertIn("Shirt &amp; Tie", body)
        self.assertIn("<td>3</td><td>&#8358;37.05</td>", body)
        self.assertIn("Shoes", body)
        self.assertIn("40.00", body)

    def test_legacy_event_has_neutral_greeting(self):
        self.assertEqual(payment_receipt_details({}), ("Hello,", ""))
