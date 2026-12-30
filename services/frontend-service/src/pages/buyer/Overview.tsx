import { Link } from "react-router-dom";
import { TransferWizard } from "../../components/TransferWizard";
import { useState } from "react";
import { paymentsApi } from "../../api/payments";
import { WalletBalance } from "../../components/WalletBalance";
import { authApi } from "../../api/auth";
import { searchApi } from "../../api/search";
import { useShop } from "../../context/ShopContext";
import { useAuth } from "../../context/AuthContext";
import { useOnboarding } from "../../context/OnboardingContext";
import { useAsync } from "../../hooks/useAsync";
import { ProductCard } from "../../components/ProductCard";
import { LinkButton } from "../../components/ui/Button";
import { DashboardOverview, OverviewMetric, overviewPanel } from "../../components/ui/DashboardOverview";
import { ErrorState, Skeleton } from "../../components/ui/feedback";
import { Icon, type IconName } from "../../components/ui/Icon";
import { formatDate, money } from "../../lib/format";

const number = new Intl.NumberFormat();
const panelLink = "text-xs font-semibold text-accent hover:underline";
const productGrid = "grid grid-cols-2 gap-3 xl:grid-cols-4";

export default function BuyerOverview() {
  const [transferOpen, setTransferOpen] = useState(false);
  const [transferStep, setTransferStep] = useState<"details" | "confirm">("details");
  const [transferDone, setTransferDone] = useState(false);
  const [recipientDetails, setRecipientDetails] = useState<{ name: string; username: string; email: string } | null>(null);
  const [transferError, setTransferError] = useState("");
  const [checkingRecipient, setCheckingRecipient] = useState(false);
  const [recipient, setRecipient] = useState("");
  const [amount, setAmount] = useState("");
  const { user } = useAuth();
  const { profile } = useOnboarding();
  const displayName = profile?.preferred_name.trim() || user?.name || user?.username || "there";
  const { cartCount, wishlist, orders, recent } = useShop();
  const currency = profile?.currency === "USD" ? "USD" : "NGN";
  const wallet = useAsync(() => paymentsApi.wallet("buyer", currency), [currency]);
  const catalogue = useAsync((signal) => searchApi.all(signal), []);
  const featured = catalogue.data?.slice(0, 4) ?? [];
  const shopping: { label: string; value: number; to: string; icon: IconName }[] = [
    { label: "Items in cart", value: cartCount, to: "/buyer/cart", icon: "cart" },
    { label: "Saved products", value: wishlist.length, to: "/buyer/wishlist", icon: "heart" },
    { label: "Orders placed here", value: orders.length, to: "/buyer/orders", icon: "clipboard" },
  ];

  return (
    <DashboardOverview title={`Welcome back, ${displayName}`} action={
      <div className="flex flex-wrap gap-2">
        <LinkButton to="/chat" size="sm">Ask the AI assistant</LinkButton>
          <button type="button" onClick={() => setTransferOpen(true)} className="inline-flex items-center justify-center gap-2 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-slate-900 shadow-sm transition-colors hover:bg-blue-50">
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
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-ink/60">
                  <tr>
                    <th scope="col" className="pb-2 pr-3 font-medium">Product</th>
                    <th scope="col" className="pb-2 pr-3 font-medium">Date</th>
                    <th scope="col" className="pb-2 text-right font-medium">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.slice(0, 3).map((order) => (
                    <tr key={order.id} className="border-t border-dashed border-ink/10">
                      <td className="py-2 pr-3">
                        <p className="break-words font-medium">{order.name}</p>
                        <p className="text-xs text-ink/60">{number.format(order.quantity)} units</p>
                      </td>
                      <td className="whitespace-nowrap py-2 pr-3 text-xs text-ink/65">{formatDate(order.placedAt)}</td>
                      <td className="whitespace-nowrap py-2 text-right font-medium tabular-nums">{money(order.total)}</td>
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
          <h2 className="text-sm font-semibold">Shopping activity</h2>
          <ul className="mt-3 divide-y divide-dashed divide-ink/10">
            {shopping.map(({ label, value, to, icon }) => (
              <li key={label}>
                <Link to={to} className="flex items-center gap-2 rounded-lg px-2 py-2 text-sm hover:bg-brand-50">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand-50 text-accent"><Icon name={icon} size={14} /></span>
                  <span className="min-w-0 flex-1">{label}</span>
                  <span className="font-semibold tabular-nums">{number.format(value)}</span>
                </Link>
              </li>
            ))}
          </ul>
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
          <div className={productGrid}>{featured.map((product) => <ProductCard key={product.sku} product={product} />)}</div>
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
