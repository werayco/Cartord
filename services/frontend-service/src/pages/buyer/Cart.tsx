import { multiply } from "../../lib/money";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ordersApi } from "../../api/orders";
import { errorMessage } from "../../api/http";
import { useShop } from "../../context/ShopContext";
import { Button } from "../../components/ui/Button";
import { Icon } from "../../components/ui/Icon";
import { PageHeader } from "../../components/ui/StatCard";
import { EmptyState, InlineSuccess } from "../../components/ui/feedback";
import { money } from "../../lib/format";

export default function Cart() {
  const { cart, cartTotal, setQty, removeLine, completeCheckout } = useShop();
  const [placing, setPlacing] = useState(false);
  const [lineErrors, setLineErrors] = useState<Record<string, string>>({});
  const [done, setDone] = useState<number>(0);

  const checkout = async () => {
    setPlacing(true);
    setDone(0);
    const errors: Record<string, string> = {};
    let placed = 0;
    const lines = [...cart];
    if (!lines.length) { setPlacing(false); return; }
    try {
      // Cart-line keys persist across reloads; quantities distinguish changed carts.
      const key = `cart-${lines.map((line) => `${line.key}:${line.quantity}`).sort().join("|")}`;
      const [result] = await ordersApi.place(key, lines.map(({ sku, quantity }) => ({ sku, quantity })));
      if (!result) throw new Error("The order service returned no order result.");
      completeCheckout(lines.map((line) => line.sku), {
        id: result.order_id,
        sku: lines[0].sku,
        name: result.order_items.map((item) => item.item_name).join(", "),
        quantity: result.quantity,
        total: result.total_amount,
        placedAt: new Date().toISOString(),
      });
      placed = 1;
    } catch (e) {
      for (const line of lines) errors[line.sku] = errorMessage(e);
    }
    setLineErrors(errors);
    setDone(placed);
    setPlacing(false);
  };

  if (cart.length === 0) {
    return (
      <>
        <PageHeader title="Shopping cart" />
        {done > 0 && <div className="mb-4"><InlineSuccess message={`${done} order${done === 1 ? "" : "s"} placed. Track them under My orders.`} /></div>}
        <EmptyState icon="cart" title="Your cart is empty" action={<Link to="/shop" className="text-sm font-semibold text-accent hover:underline">Browse products</Link>}>
          Add something you like and it will show up here.
        </EmptyState>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Shopping cart" subtitle={`${cart.length} item${cart.length === 1 ? "" : "s"}`} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <ul className="space-y-3">
          {cart.map((l) => (
            <li key={l.sku} className="card p-4">
              <div className="flex flex-wrap items-center gap-4">
                <div className="min-w-0 flex-1">
                  <Link to={`/product/${encodeURIComponent(l.sku)}`} className="font-bold hover:underline">{l.name}</Link>
                  <p className="text-sm text-ink/50">{money(l.unit_price)} each</p>
                </div>
                <div className="flex items-center rounded-full border border-ink/15">
                  <button className="p-2 disabled:opacity-40" disabled={placing || l.quantity <= 1} onClick={() => setQty(l.sku, l.quantity - 1)} aria-label={`Decrease ${l.name}`}><Icon name="minus" size={14} /></button>
                  <span className="w-8 text-center text-sm font-bold">{l.quantity}</span>
                  <button className="p-2 disabled:opacity-40" disabled={placing || (l.max > 0 && l.quantity >= l.max)} onClick={() => setQty(l.sku, l.quantity + 1)} aria-label={`Increase ${l.name}`}><Icon name="plus" size={14} /></button>
                </div>
                <p className="w-24 text-right font-extrabold">{money(multiply(l.unit_price, l.quantity))}</p>
                <button className="rounded-full p-2 text-ink/50 hover:bg-red-50 hover:text-red-600" disabled={placing} onClick={() => removeLine(l.sku)} aria-label={`Remove ${l.name}`}><Icon name="trash" size={16} /></button>
              </div>
              {lineErrors[l.sku] && <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{lineErrors[l.sku]}</p>}
            </li>
          ))}
        </ul>

        <aside className="card h-fit space-y-4 p-5">
          <h2 className="text-lg font-bold">Order summary</h2>
          <div className="flex items-center justify-between text-sm"><span className="text-ink/60">Subtotal</span><span className="font-semibold">{money(cartTotal)}</span></div>
          <div className="flex items-center justify-between border-t border-ink/5 pt-4"><span className="font-bold">Total</span><span className="text-xl font-extrabold">{money(cartTotal)}</span></div>
          <Button size="lg" className="w-full" loading={placing} onClick={checkout}>Place order</Button>
          <p className="text-xs text-ink/55">Your wallet is charged in NGN. USD figures are display estimates only. All cart items share one order ID and are paid together from your wallet. Stock and price are confirmed by the order service.</p>
          {done > 0 && <InlineSuccess message={`${done} order${done === 1 ? "" : "s"} placed.`} />}
        </aside>
      </div>
    </>
  );
}
