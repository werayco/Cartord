import { Link } from "react-router-dom";
import { TransferWizard } from "../../components/TransferWizard";
import { useState } from "react";
import { ordersApi } from "../../api/orders";
import { paymentsApi } from "../../api/payments";
import { WalletBalance } from "../../components/WalletBalance";
import { searchApi } from "../../api/search";
import { useShop } from "../../context/ShopContext";
import { useAuth } from "../../context/AuthContext";
import { useOnboarding } from "../../context/OnboardingContext";
import { useAsync } from "../../hooks/useAsync";
import { ProductCard } from "../../components/ProductCard";
import { DashboardOverview, OverviewMetric, overviewPanel } from "../../components/ui/DashboardOverview";
import { ErrorState, Skeleton } from "../../components/ui/feedback";
import { Icon } from "../../components/ui/Icon";
import { formatDate, humanize, money } from "../../lib/format";

const number = new Intl.NumberFormat();
const panelLink = "text-xs font-semibold text-accent hover:underline";
const productGrid = "grid grid-cols-2 gap-3 xl:grid-cols-4";

export default function BuyerOverview() {
  const [transferOpen, setTransferOpen] = useState(false);
  const { user } = useAuth();
  const { profile } = useOnboarding();
  const displayName = profile?.preferred_name.trim() || user?.name || user?.username || "there";
  const { cartCount, wishlist, orders, recent } = useShop();
  const currency = profile?.currency === "USD" ? "USD" : "NGN";
  const wallet = useAsync(() => paymentsApi.wallet("buyer", currency), [currency]);
  const catalogue = useAsync((signal) => searchApi.all(signal), []);
  const featured = catalogue.data?.slice(0, 4) ?? [];
  const orderStatus = useAsync((signal) => ordersApi.summary(signal), []);
  const reorder = [...new Set(orders.map((order) => order.sku))]
    .map((sku) => catalogue.data?.find((product) => product.sku === sku))
    .filter((product) => product !== undefined).slice(0, 3);


  return (
    <DashboardOverview title={`Welcome back, ${displayName}`} action={
      <div className="flex flex-wrap gap-2">
        <Link to="/chat" className="inline-flex items-center gap-2 rounded-full bg-emerald-500/10 px-3 py-2 text-xs font-semibold text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300"><Icon name="chat" size={15} />Ask the AI assistant</Link>
          <button type="button" onClick={() => setTransferOpen(true)} className="inline-flex items-center justify-center gap-2 rounded-full border border-ink/20 bg-transparent px-3 py-2 text-xs font-semibold text-ink transition-colors hover:bg-ink/5">
          <Icon name="send" size={15} /> Transfer money
        </button>
      </div>
    }>
      {transferOpen && <TransferWizard wallet={wallet.data} close={() => setTransferOpen(false)} completed={wallet.reload} />}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        <OverviewMetric label="Wallet balance" loading={wallet.loading} value={wallet.error ? "—" : <WalletBalance wallet={wallet.data} currency={currency} />} note="Buyer wallet" />
        <OverviewMetric label="Items in cart" value={number.format(cartCount)} />
        <OverviewMetric label="Saved products" value={number.format(wishlist.length)} />
        <OverviewMetric label="Orders placed here" value={number.format(orders.length)} note="This device only" />
        <OverviewMetric label="Recently viewed" value={number.format(recent.length)} />
      </div>

      {wallet.error && <ErrorState message={wallet.error} onRetry={wallet.reload} />}

      <div className="grid gap-3 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section className={overviewPanel}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold">Recent orders</h2>
              <p className="mt-1 text-xs text-ink/60">Orders placed on this device</p>
            </div>
            <Link to="/buyer/orders" className={panelLink}>View all orders</Link>
          </div>
          {orders.length ? (
            <div className="min-w-0">
              <table className="w-full table-fixed text-left text-sm">
                <thead className="bg-ink/5 text-xs text-ink/60">
                  <tr>
                    <th scope="col" className="w-[45%] px-2 py-2 font-medium">Product</th>
                    <th scope="col" className="w-[25%] px-2 py-2 font-medium">Date</th>
                    <th scope="col" className="w-[30%] px-2 py-2 text-right font-medium">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.slice(0, 3).map((order) => (
                    <tr key={order.id} className="border-t border-ink/15 transition-colors hover:bg-ink/5">
                      <td className="min-w-0 px-2 py-3">
                        <p className="truncate font-medium" title={order.name}>{order.name}</p>
                        <p className="text-xs text-ink/60">{number.format(order.quantity)} units</p>
                        <span className="mt-1 inline-flex max-w-full rounded-full bg-ink/5 px-2 py-0.5 text-[10px] font-medium text-ink/70">{humanize(orderStatus.data?.orders?.find((record) => record.id === order.id)?.status || "Status unavailable")}</span>
                      </td>
                      <td className="px-2 py-3 text-xs text-ink/65 tabular-nums">{formatDate(order.placedAt)}</td>
                      <td className="break-words px-2 py-3 text-right text-xs font-medium tabular-nums sm:text-sm">{money(order.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="border-t border-dashed border-ink/10 pt-3 text-sm text-ink/60">
              No orders placed from this device yet. <Link to="/shop" className="font-semibold text-accent hover:underline">Browse products</Link>
            </p>
          )}
        </section>

        <section className={overviewPanel}>
          <h2 className="text-sm font-semibold">Buy it again</h2>
          <p className="mt-1 text-xs text-ink/60">Revisit your recent purchases at current prices.</p>
          <ul className="mt-3 divide-y divide-ink/15">
            {reorder.map((product) => (
              <li key={product.sku}>
                <Link to={`/product/${encodeURIComponent(product.sku)}`} className="flex min-w-0 items-center gap-3 rounded-lg py-3 text-sm hover:bg-ink/5">
                  <Icon name="package" size={20} className="shrink-0 text-ink/50" />
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{product.name}</span><span className="text-xs tabular-nums text-ink/60">{money(product.unit_price)}</span></span>
                  <span className="shrink-0 text-xs font-semibold">View item ?</span>
                </Link>
              </li>
            ))}
          </ul>
          {!reorder.length && <p className="mt-4 text-sm text-ink/60">{catalogue.loading ? "Loading recent products?" : "Your available recent purchases will appear here."}</p>}
          <Link to="/buyer/orders" className="mt-3 inline-block text-xs font-semibold hover:underline">Explore your orders ?</Link>
        </section>
      </div>

      <section className={overviewPanel}>
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold">From the catalogue</h2>
          <Link to="/shop" className={panelLink}>Browse all products</Link>
        </div>
        {catalogue.error ? (
          <ErrorState message={catalogue.error} onRetry={catalogue.reload} />
        ) : catalogue.loading ? (
          <div className={productGrid}>{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-64" />)}</div>
        ) : featured.length ? (
          <div className={productGrid}>{featured.map((product) => <ProductCard key={product.sku} product={product} dashboard />)}</div>
        ) : (
          <p className="text-sm text-ink/60">No products have been listed yet.</p>
        )}
      </section>

      <section className={overviewPanel}>
        <h2 className="mb-3 text-sm font-semibold">Recently viewed</h2>
        {recent.length ? (
          <div className={productGrid}>{recent.slice(0, 4).map((product) => <ProductCard key={product.sku} product={product} compact />)}</div>
        ) : (
          <p className="text-sm text-ink/60">Products you open will appear here.</p>
        )}
      </section>
    </DashboardOverview>
  );
}
