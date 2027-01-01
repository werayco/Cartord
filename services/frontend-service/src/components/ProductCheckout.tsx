import { useRef, useState } from "react";
import type { Product } from "../api/types";
import { ordersApi } from "../api/orders";
import { errorMessage } from "../api/http";
import { useShop } from "../context/ShopContext";
import { money } from "../lib/format";
import { displayMoney, multiply } from "../lib/money";
import { uid } from "../lib/uid";
import { Button } from "./ui/Button";

export function ProductCheckout({ product, quantity, onSubmittingChange }: { product: Product; quantity: number; onSubmittingChange: (busy: boolean) => void }) {
  const { completeCheckout } = useShop();
  const [review, setReview] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState("");
  const [orderId, setOrderId] = useState("");
  const pending = useRef(false);
  // Keep the same key when retrying an uncertain network response.
  const key = useRef(`buy-${uid()}`);
  const total = multiply(product.unit_price, quantity);
  const unavailable = product.available_quantity < quantity || quantity < 1;

  const confirm = async () => {
    if (pending.current || orderId || unavailable) return;
    pending.current = true;
    onSubmittingChange(true);
    setPlacing(true);
    setError("");
    try {
      const [result] = await ordersApi.place(key.current, [{ sku: product.sku, quantity }]);
      if (!result) throw new Error("The order service returned no order result.");
      // Buying now must not remove any items previously saved in the cart.
      completeCheckout([], {
        id: result.order_id, sku: product.sku, name: product.name,
        quantity: result.quantity, total: result.total_amount, placedAt: new Date().toISOString(),
      });
      setOrderId(result.order_id);
      setReview(false);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      pending.current = false;
      onSubmittingChange(false);
      setPlacing(false);
    }
  };

  if (orderId) return <p role="status" className="text-sm text-accent">Order submitted. Payment is processing. Reference: {orderId}</p>;

  return (
    <div>
      {!review ? <Button disabled={unavailable} onClick={() => setReview(true)}>Checkout now</Button> : (
        <section aria-label="Review checkout" className="rounded-xl border border-ink/15 p-4 space-y-3">
          <h2 className="font-bold">Review checkout</h2>
          <p className="text-sm">{product.name} × {quantity}</p>
          <p className="font-bold">Total: {money(total)}</p>
          <p className="text-sm text-ink/70">Wallet charge: {displayMoney(total, "NGN", null)}. Stock and price are checked when you confirm.</p>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <div className="flex gap-2">
            <Button variant="outline" disabled={placing} onClick={() => setReview(false)}>Cancel</Button>
            <Button loading={placing} disabled={unavailable} onClick={confirm}>Confirm order</Button>
          </div>
        </section>
      )}
    </div>
  );
}
