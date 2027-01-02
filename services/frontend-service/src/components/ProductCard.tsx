import { Link, useNavigate } from "react-router-dom";
import type { Product } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useShop } from "../context/ShopContext";
import { money } from "../lib/format";
import { Button } from "./ui/Button";
import { Icon } from "./ui/Icon";

export function ProductVisual({ product, className = "h-36", catalogue = false }: { product: Product; className?: string; catalogue?: boolean }) {
  const image = product.images?.[0];
  if (image) {
    return (
      <img
        src={image.url}
        alt={image.alt_text || product.name}
        loading={catalogue ? "lazy" : undefined}
        className={`w-full rounded-xl ${catalogue ? "landing-soft object-contain transition-transform duration-300 motion-safe:group-hover:scale-[1.03]" : "object-cover"} ${className}`}
      />
    );
  }

  if (catalogue) {
    return (
      <div className={`grid place-items-center rounded-xl landing-preview landing-accent ${className}`} aria-hidden="true">
        <span className="grid h-12 w-12 place-items-center rounded-2xl border landing-border landing-surface sm:h-16 sm:w-16"><Icon name="package" className="h-6 w-6 sm:h-8 sm:w-8" /></span>
      </div>
    );
  }

  return (
    <div className={`product-placeholder flex items-center justify-center rounded-xl text-4xl font-extrabold bg-brand-100 text-accent ${className}`} aria-hidden="true">
      {product.name.trim().charAt(0).toUpperCase() || "?"}
    </div>
  );
}

export function StockBadge({ qty }: { qty: number }) {
  if (qty <= 0) return <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-700">Out of stock</span>;
  if (qty < 10) return <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">Only {qty} left</span>;
  return <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-accent">In stock</span>;
}

export function ProductCard({ product, compact = false, catalogue = false, dashboard = false }: { product: Product; compact?: boolean; catalogue?: boolean; dashboard?: boolean }) {
  const { role, status } = useAuth();
  const navigate = useNavigate();
  const productPath = `/product/${encodeURIComponent(product.sku)}`;
  const productLink = status === "authed" ? productPath : `/signin?redirect=${encodeURIComponent(productPath)}`;
  const { addToCart, toggleWish, isWished, cart, setQty, removeLine } = useShop();
  const quantity = cart.find((line) => line.sku === product.sku)?.quantity ?? 0;
  const wished = isWished(product.sku);
  const soldOut = product.available_quantity <= 0;

  return (
    <article className={dashboard ? "flex min-w-0 flex-col rounded-2xl border border-ink/10 bg-surface p-3" : catalogue ? "flex min-w-0 flex-col rounded-2xl border landing-border landing-surface p-2 transition-shadow hover:shadow-card sm:rounded-3xl sm:p-3" : "card flex flex-col p-3"}>
      <div className="relative">
        <Link to={productLink} aria-label={`View ${product.name}`} className={catalogue ? "group block overflow-hidden rounded-xl" : undefined}>
          <ProductVisual product={product} catalogue={catalogue} className={catalogue ? "aspect-[6/5]" : compact ? "h-24" : "h-36"} />
        </Link>
        {role === "buyer" && (
          <button
            onClick={() => toggleWish(product)}
            aria-pressed={wished}
            aria-label={wished ? "Remove from wishlist" : "Add to wishlist"}
            className={`absolute right-2 top-2 rounded-full bg-surface/95 shadow-sm hover:bg-surface ${catalogue ? "p-2" : "p-1.5"}`}
          >
            <Icon name="heart" size={16} className={wished ? "fill-red-500 text-red-500" : "text-ink/60"} />
          </button>
        )}
      </div>
      <div className={`mt-3 flex flex-1 flex-col gap-1 ${catalogue ? "px-1" : ""}`}>
        <Link to={productLink} className={`line-clamp-2 font-bold hover:underline ${catalogue ? "text-sm sm:text-base" : "text-sm"}`}>
          {product.name}
        </Link>
        <p className={`truncate text-xs ${catalogue ? "landing-muted" : "text-ink/60"}`}>SKU {product.sku}</p>
        <div className={`mt-auto flex items-center justify-between pt-2 ${catalogue || dashboard ? "flex-wrap gap-2" : ""}`}>
          <span className={catalogue ? "text-base font-semibold tracking-tight landing-accent sm:text-lg" : "text-base font-extrabold"}>{money(product.unit_price)}</span>
          <StockBadge qty={product.available_quantity} />
        </div>
      </div>
      {!compact && dashboard ? (
        quantity > 0 ? <div className="mt-3 flex items-center justify-between rounded-lg border border-ink/15 p-1" aria-label={`Quantity for ${product.name}`}>
          <button type="button" onClick={() => quantity === 1 ? removeLine(product.sku) : setQty(product.sku, quantity - 1)} aria-label={`Decrease quantity of ${product.name}`} className="h-8 w-8 rounded-md hover:bg-ink/5">−</button>
          <span className="text-xs tabular-nums" aria-live="polite">{quantity} in cart</span>
          <button type="button" onClick={() => addToCart(product)} disabled={quantity >= product.available_quantity} aria-label={`Increase quantity of ${product.name}`} className="h-8 w-8 rounded-md hover:bg-ink/5 disabled:opacity-30">+</button>
        </div> : <button type="button" disabled={soldOut} onClick={() => addToCart(product)} className="mt-3 flex min-h-10 items-center justify-center gap-2 rounded-lg border border-ink/15 bg-ink/5 text-xs font-semibold hover:bg-ink/10 disabled:opacity-40"><Icon name="cart" size={14} />{soldOut ? "Unavailable" : "Add to cart"}</button>
      ) : !compact && (
        <Button variant={catalogue ? "ghost" : "outline"} size="sm" className={`mt-3 w-full ${catalogue ? "min-h-9 landing-secondary" : ""}`} disabled={role === "buyer" && soldOut} onClick={() => {
          if (role !== "buyer") {
            const from = `${productPath}?addToCart=1`;
            navigate(`/signin?redirect=${encodeURIComponent(from)}`);
            return;
          }
          addToCart(product);
        }}>
          <Icon name="cart" size={14} /> {soldOut ? "Unavailable" : "Add to cart"}
        </Button>
      )}
    </article>
  );
}
