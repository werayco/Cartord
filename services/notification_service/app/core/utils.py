import html
from decimal import Decimal


def payment_receipt_details(event: dict) -> tuple[str, str]:
    name = str(event.get("customer_name") or "").strip()
    greeting = f"Dear {html.escape(name)}," if name else "Hello,"
    rows = []
    for item in event.get("order_items") or []:
        label = html.escape(str(item.get("item_name") or item.get("sku") or "Item"))
        quantity = html.escape(str(item.get("item_quantity", "")))
        amount = Decimal(str(item.get("item_amount", 0)))
        rows.append(f"<tr><td>{label}</td><td>{quantity}</td><td>&#8358;{amount:,.2f}</td></tr>")
    if not rows:
        return greeting, ""
    table = (
        "<h2>Order items</h2><table><thead><tr>"
        "<th>Item</th><th>Quantity</th><th>Line total</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )
    return greeting, table
