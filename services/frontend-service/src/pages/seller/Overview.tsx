import { useOnboarding } from "../../context/OnboardingContext";
import { Link } from "react-router-dom";
import { inventoryApi } from "../../api/inventory";
import { paymentsApi } from "../../api/payments";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { DashboardOverview, OverviewMetric, overviewPanel } from "../../components/ui/DashboardOverview";
import { LinkButton } from "../../components/ui/Button";
import { ErrorState, Skeleton } from "../../components/ui/feedback";
import { StockBadge } from "../../components/ProductCard";
import { useCurrency } from "../../context/CurrencyContext";

const number = new Intl.NumberFormat();


export default function SellerOverview() {
  const { user } = useAuth();
  const { profile } = useOnboarding();
  const money = useCurrency();
  const products = useAsync((signal) => inventoryApi.list(signal), []);
  const wallet = useAsync(() => paymentsApi.wallet("seller"), []);
  const list = products.data ?? [];
  const available = list.reduce((total, product) => total + product.available_quantity, 0);
  const reserved = list.reduce((total, product) => total + product.reserved_quantity, 0);
  const out = list.filter((product) => product.available_quantity <= 0).length;
  const low = list.filter((product) => product.available_quantity > 0 && product.available_quantity <= 5).length;
  const healthy = list.length - low - out;
  const stockGroups = [
    { label: "In stock", detail: "More than 5 units", count: healthy, color: "bg-emerald-500" },
    { label: "Low stock", detail: "1 to 5 units", count: low, color: "bg-amber-400" },
    { label: "Out of stock", detail: "0 units", count: out, color: "bg-rose-400" },
  ];
  const availableShare = available + reserved ? Math.round((available / (available + reserved)) * 100) : 0;
  const topStock = [...list].sort((a, b) => b.available_quantity - a.available_quantity).slice(0, 5);
  const maxStock = Math.max(1, topStock[0]?.available_quantity ?? 0);
  const metrics = [
    { label: "Wallet balance", value: money(wallet.data?.balance), note: "Seller wallet", isWallet: true },
    { label: "Total products", value: number.format(list.length), note: "In your catalog" },
    { label: "Available units", value: number.format(available), note: "Ready to sell" },
    { label: "Reserved units", value: number.format(reserved), note: "Held for orders" },
    { label: "Low or out of stock", value: number.format(low + out), note: "Products to review" },
  ];

  return (
    <DashboardOverview title={`Welcome back, ${profile?.preferred_name || user?.name || user?.username || "there"}`} action={<LinkButton to="/seller/products/new" size="sm">Add product</LinkButton>}>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        {metrics.map(({ label, value, note, isWallet }) => {
          const source = isWallet ? wallet : products;
          return (
            <OverviewMetric key={label} label={label} note={note} loading={source.loading} value={source.error ? "—" : value} />
          );
        })}
      </div>

      {wallet.error && <ErrorState message={wallet.error} onRetry={wallet.reload} />}
      {products.error ? (
        <ErrorState message={products.error} onRetry={products.reload} />
      ) : products.loading ? (
        <Skeleton className="h-72" />
      ) : (
        <>
          <div className="grid gap-3 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <section className={overviewPanel}>
              <h2 className="text-sm font-semibold">Stock by product</h2>
              <p className="mt-1 text-xs text-ink/60">Products with the most available units</p>
              {topStock.length ? (
                <ul className="mt-5 space-y-3">
                  {topStock.map((product) => (
                    <li key={product.sku}>
                      <div className="mb-1 flex justify-between gap-3 text-xs">
                        <span className="truncate" title={product.name}>{product.name}</span>
                        <span className="font-medium tabular-nums">{number.format(product.available_quantity)}</span>
                      </div>
                      <div aria-hidden="true" className="h-2 rounded-full bg-ink/5">
                        <div className="h-full rounded-full bg-brand-500" style={{ width: `${product.available_quantity / maxStock * 100}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-5 text-sm text-ink/60">Add a product to see its stock here.</p>}
            </section>

            <section className={overviewPanel}>
              <h2 className="text-sm font-semibold">Stock health</h2>
              <p className="mt-1 text-xs text-ink/60">Products by availability</p>
              <ul className="mt-5 grid grid-cols-3 gap-3">
                {stockGroups.map(({ label, detail, count, color }) => (
                  <li key={label} className="flex min-w-0 flex-col">
                    <span className="text-sm font-semibold tabular-nums">{number.format(count)}</span>
                    <div aria-hidden="true" className="my-2 flex h-24 items-end rounded-lg bg-ink/5">
                      <div className={`w-full rounded-lg ${color}`} style={{ height: `${list.length ? count / list.length * 100 : 0}%` }} />
                    </div>
                    <span className="text-xs font-semibold">{label}</span>
                    <span className="mt-1 text-xs text-ink/60">{detail}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <section className={overviewPanel}>
              <h2 className="text-sm font-semibold">Unit availability</h2>
              <div className="relative mx-auto mt-5 grid aspect-square w-28 place-items-center rounded-full" style={{
                background: `conic-gradient(#3b82f6 ${availableShare}%, rgb(var(--app-text) / 0.09) 0)`,
              }}>
                <div className="grid h-[85%] w-[85%] place-content-center rounded-full bg-surface text-center">
                  <span className="text-xl font-semibold tabular-nums">{availableShare}%</span>
                  <span className="text-xs text-ink/60">Available</span>
                </div>
              </div>
              <p className="mt-4 border-t border-dashed border-ink/10 pt-3 text-center text-xs text-ink/65">
                {number.format(available + reserved)} total units
              </p>
            </section>

            <section className={overviewPanel}>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-sm font-semibold">Your products</h2>
                <Link to="/seller/products" className="text-xs font-semibold text-accent hover:underline">Manage all</Link>
              </div>
              {list.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs text-ink/60">
                      <tr>
                        <th scope="col" className="pb-2 pr-3 font-medium">Product</th>
                        <th scope="col" className="pb-2 pr-3 font-medium">Stock</th>
                        <th scope="col" className="pb-2 text-right font-medium">Unit price</th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.slice(0, 5).map((product) => (
                        <tr key={product.sku} className="border-t border-dashed border-ink/10">
                          <td className="py-2 pr-3">
                            <p className="font-medium">{product.name}</p>
                            <p className="text-xs text-ink/60">{product.sku}</p>
                          </td>
                          <td className="whitespace-nowrap py-2 pr-3"><StockBadge qty={product.available_quantity} /></td>
                          <td className="whitespace-nowrap py-2 text-right font-medium tabular-nums">{money(product.unit_price)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="py-3 text-sm text-ink/60">No products yet. Add your first one to start selling.</p>}
            </section>
          </div>
        </>
      )}
    </DashboardOverview>
  );
}
