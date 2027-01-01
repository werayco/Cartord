import { sum } from "../../lib/money";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ordersApi, type CustomerOrder } from "../../api/orders";
import { searchApi } from "../../api/search";
import type { Product } from "../../api/types";
import { useShop } from "../../context/ShopContext";
import { useAsync } from "../../hooks/useAsync";
import { StatCard } from "../../components/ui/StatCard";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/feedback";
import { formatDate, humanize, money } from "../../lib/format";
import { Icon } from "../../components/ui/Icon";

const actionClass = "inline-flex items-center justify-center rounded-lg border border-ink/15 px-3 py-2 text-xs font-semibold hover:bg-ink/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-40";
const filters = ["all", "confirmed", "delivered", "cancelled"] as const;

function Thumbnail({ product }: { product?: Product }) {
  const [failed, setFailed] = useState(false);
  const image = product?.images?.[0];
  return <div className="grid h-12 w-12 shrink-0 place-items-center overflow-hidden rounded-lg border border-ink/10 bg-ink/5 text-ink/40">
    {image && !failed ? <img src={image.url} alt="" loading="lazy" onError={() => setFailed(true)} className="h-full w-full object-contain" /> : <Icon name="package" size={22} />}
  </div>;
}

function OrderCard({ order, products }: { order: CustomerOrder; products: Map<string, Product> }) {
  const [copyMessage, setCopyMessage] = useState("");
  const { addToCart } = useShop();
  const navigate = useNavigate();
  async function copyOrderId() {
    try {
      await navigator.clipboard.writeText(order.id);
      setCopyMessage("Order ID copied.");
    } catch {
      setCopyMessage(`Copy this order ID: ${order.id}`);
    }
  }
  const successful = ["confirmed", "shipped", "delivered"].includes(order.status);
  return <li className="card overflow-hidden">
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-ink/10 bg-ink/[0.02] px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <div className="flex items-center gap-1">
          <span className="text-sm font-bold" title={order.id}>Order #{order.id.slice(0, 8)}</span>
          <button type="button" onClick={copyOrderId} aria-label={`Copy order ID ${order.id}`} title="Copy full order ID" className="rounded p-1.5 text-ink/60 hover:bg-ink/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent"><Icon name="clipboard" size={14} /></button>
        </div>
        {order.created_at && <span className="text-xs text-ink/60">Date: {formatDate(order.created_at)}</span>}
      </div>
      <div className="flex items-center gap-4">
        <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-xs font-semibold ${successful ? "bg-green-100 text-green-800" : order.status === "cancelled" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}><span className="h-1.5 w-1.5 rounded-full bg-current" />{humanize(order.status)}</span>
        <span className="text-sm font-bold tabular-nums">{money(order.total_amount)}</span>
      </div>
    </div>
    {copyMessage && <p role="status" className="break-all px-4 pt-2 text-xs text-ink/60">{copyMessage}</p>}
    <ul className="divide-y divide-ink/10 px-4">
      {order.order_items.map((item) => {
        const product = products.get(item.sku);
        return <li key={item.sku} className="flex flex-wrap items-center gap-3 py-4">
          <Thumbnail product={product} />
          <div className="min-w-0 flex-1">
            <Link to={`/product/${encodeURIComponent(item.sku)}`} className="text-sm font-bold hover:underline">{item.item_name}</Link>
            <p className="mt-1 text-xs text-ink/60">Quantity: {item.item_quantity} {item.item_quantity === 1 ? "unit" : "units"}<span className="mx-2">·</span>SKU: {item.sku}</p>
          </div>
          <div className="flex w-full justify-end gap-2 sm:w-auto">
            <Link to={`/product/${encodeURIComponent(item.sku)}`} className={actionClass} aria-label={`View details for ${item.item_name}`}>View Details</Link>
            <button type="button" className={actionClass} disabled={!product || product.available_quantity <= 0} title={!product ? "Product currently unavailable" : product.available_quantity <= 0 ? "Out of stock" : "Add to cart and review"} onClick={() => { if (product && product.available_quantity > 0) { addToCart(product, item.item_quantity); navigate("/buyer/cart"); } }}>Buy Again</button>
          </div>
        </li>;
      })}
    </ul>
  </li>;
}

export default function BuyerOrders() {
  const summary = useAsync((signal) => ordersApi.summary(signal), []);
  const catalogue = useAsync((signal) => searchApi.all(signal), []);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<typeof filters[number]>("all");
  const [days, setDays] = useState("all");
  const [newest, setNewest] = useState(true);
  const records = summary.data?.orders ?? [];
  const successfulOrders = records.filter((order) => ["confirmed", "shipped", "delivered"].includes(order.status));
  const spend = sum(successfulOrders.map((order) => order.total_amount));
  const summaryError = summary.data?.error ? summary.data.message : null;
  const products = new Map((catalogue.data ?? []).map((product) => [product.sku, product]));
  const search = query.trim().toLowerCase();
  const matching = records.filter((order) => {
    const matchesSearch = [order.id, ...order.order_items.flatMap((item) => [item.item_name, item.sku])].some((value) => value.toLowerCase().includes(search));
    const matchesDate = days === "all" || (order.created_at && Date.parse(order.created_at) >= Date.now() - Number(days) * 86400000);
    return matchesSearch && matchesDate;
  });
  const visible = matching.filter((order) => status === "all" || order.status === status).sort((a, b) => {
    const timeA = Date.parse(a.created_at ?? "") || 0;
    const timeB = Date.parse(b.created_at ?? "") || 0;
    return newest ? timeB - timeA : timeA - timeB;
  });
  return <>
    <h1 className="mb-4 text-xl font-semibold tracking-tight">Orders</h1>
    {summary.error || summaryError ? <ErrorState message={summary.error || summaryError || "Couldn't load orders."} onRetry={summary.reload} /> : summary.loading ? <div className="space-y-4"><div className="grid gap-4 sm:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-24" />)}</div><Skeleton className="h-32" /><Skeleton className="h-32" /></div> : <>
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Orders" icon="package" value={records.length} note="All time" />
        <StatCard label="Delivered" icon="check" value={successfulOrders.length} note="Successful / confirmed orders" />
        <StatCard label="Spent" icon="card" value={money(spend)} note="Successful orders" />
      </div>
      <div className="my-5 flex flex-wrap items-center gap-3">
        <label className="card flex min-w-0 flex-1 items-center gap-2 px-3 py-2.5 sm:min-w-64">
          <Icon name="search" size={16} className="shrink-0 text-ink/50" />
          <input type="search" aria-label="Search orders" placeholder="Search orders, products, or order ID..." value={query} onChange={(event) => setQuery(event.target.value)} className="min-w-0 w-full bg-transparent text-xs outline-none placeholder:text-ink/50" />
        </label>
        <div className="flex max-w-full flex-wrap gap-1 rounded-lg bg-ink/5 p-1" aria-label="Filter by order status">
          {filters.map((filter) => <button key={filter} type="button" aria-pressed={status === filter} onClick={() => setStatus(filter)} className={`rounded-md px-3 py-2 text-xs transition-colors ${status === filter ? "card font-semibold" : "text-ink/60 hover:text-ink"}`}>{filter === "all" ? "All Orders" : humanize(filter)} ({matching.filter((order) => filter === "all" || order.status === filter).length})</button>)}
        </div>
        <div className="flex gap-2 sm:ml-auto">
          <select aria-label="Order date range" value={days} onChange={(event) => setDays(event.target.value)} className="card px-3 py-2 text-xs"><option value="all">All time</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option></select>
          <button type="button" onClick={() => setNewest(!newest)} className="card flex items-center gap-2 px-3 py-2 text-xs font-semibold"><Icon name="arrow" size={14} className={newest ? "rotate-90" : "-rotate-90"} />{newest ? "Newest first" : "Oldest first"}</button>
        </div>
      </div>
      {catalogue.error && <p role="status" className="mb-3 text-xs text-ink/60">Product images and Buy Again are temporarily unavailable. <button type="button" onClick={catalogue.reload} className="underline">Retry catalogue</button></p>}
      {visible.length ? <ul className="space-y-3">{visible.map((order) => <OrderCard key={order.id} order={order} products={products} />)}</ul> : <EmptyState icon="package" title={records.length ? "No matching orders" : "No orders yet"} action={records.length ? <button type="button" className="text-sm font-semibold text-accent" onClick={() => { setQuery(""); setStatus("all"); setDays("all"); }}>Clear filters</button> : <Link to="/shop" className="text-sm font-semibold text-accent">Start shopping</Link>}>{records.length ? "Try another search or date range." : "Your orders will appear here after checkout."}</EmptyState>}
    </>}
  </>;
}
