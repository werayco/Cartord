import { sum } from "../../lib/money";
import { Link } from "react-router-dom";
import { ordersApi, type CustomerOrder } from "../../api/orders";
import { useAsync } from "../../hooks/useAsync";
import { PageHeader, StatCard } from "../../components/ui/StatCard";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/feedback";
import { formatDate, humanize, money } from "../../lib/format";

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-amber-100 text-amber-900",
  confirmed: "bg-brand-50 text-accent",
  shipped: "bg-sky-100 text-sky-900",
  delivered: "bg-lime-100 text-lime-900",
  cancelled: "bg-ink/10 text-ink/60",
  failed: "bg-red-100 text-red-800",
};

const CLOSED = new Set(["cancelled", "failed"]);

function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold capitalize ${STATUS_STYLE[status] ?? "bg-ink/10 text-ink/70"}`}>
      {humanize(status)}
    </span>
  );
}

function OrderCard({ order }: { order: CustomerOrder }) {
  return (
    <li className="card p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <StatusBadge status={order.status} />
          <p className="mt-2 break-all font-mono text-xs text-ink/60">{order.id}</p>
          {order.created_at && <p className="text-sm text-ink/55">{formatDate(order.created_at)}</p>}
          <ul className="mt-3 space-y-2">
            {order.order_items.map((item) => (
              <li key={item.sku} className="text-sm">
                <Link to={`/product/${encodeURIComponent(item.sku)}`} className="font-bold hover:underline">{item.item_name}</Link>
                <span> ? {item.item_quantity} units ? {money(item.item_amount)}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-lg font-extrabold">{money(order.total_amount)}</p>
      </div>
    </li>
  );
}

export default function BuyerOrders() {
  const summary = useAsync((signal) => ordersApi.summary(signal), []);

  const records = summary.data?.orders ?? [];
  const delivered = records.filter((order) => order.status === "delivered").length;
  const closed = records.filter((order) => CLOSED.has(order.status)).length;
  const active = records.length - delivered - closed;
  const spend = summary.data?.total_spend ?? sum(records.filter(order => order.status === "delivered").map(order => order.total_amount));
  const summaryError = summary.data?.error ? summary.data.message : null;

  return (
    <>
      <PageHeader title="My orders" subtitle="Orders placed with your account." />

      {summary.error || summaryError ? (
        <ErrorState message={summary.error || summaryError || "Couldn't load orders."} onRetry={summary.reload} />
      ) : summary.loading ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}
          </div>
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : records.length === 0 ? (
        <EmptyState icon="package" title="No orders yet" action={<Link to="/shop" className="text-sm font-semibold text-accent hover:underline">Start shopping</Link>}>
          When you check out, each order will show up here with its status.
        </EmptyState>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Orders" icon="package" value={records.length} />
            <StatCard label="Active" icon="truck" value={active} note="Pending, confirmed, or shipped" />
            <StatCard label="Delivered" icon="check" value={delivered} />
            <StatCard label="Spent" icon="wallet" value={money(spend)} note="Delivered orders" />
          </div>
          <ul className="mt-6 space-y-3">
            {records.map((order) => (
              <OrderCard key={order.id} order={order} />
            ))}
          </ul>
        </>
      )}
    </>
  );
}
