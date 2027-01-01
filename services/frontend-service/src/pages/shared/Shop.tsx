import { decimal } from "../../lib/money";
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { searchApi } from "../../api/search";
import { useAsync } from "../../hooks/useAsync";
import { ProductCard } from "../../components/ProductCard";
import { Icon } from "../../components/ui/Icon";
import { Button } from "../../components/ui/Button";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/feedback";

type Sort = "relevance" | "price-asc" | "price-desc";

const PAGE_SIZE = 30;

export default function Shop() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const [draft, setDraft] = useState(query);
  const [sort, setSort] = useState<Sort>("relevance");
  const [inStockOnly, setInStockOnly] = useState(false);

  useEffect(() => setDraft(query), [query]);

  const setQueryParam = (next: string) => {
    setParams((current) => {
      const nextParams = new URLSearchParams(current);
      if (next) nextParams.set("q", next);
      else nextParams.delete("q");
      nextParams.delete("page");
      return nextParams;
    });
  };

  useEffect(() => {
    const next = draft.trim();
    if (next === query) return;
    const timer = window.setTimeout(() => setQueryParam(next), 300);
    return () => window.clearTimeout(timer);
  }, [draft, query]);

  const { data, loading, error, reload } = useAsync(
    (s) => (query ? searchApi.items(query, s) : searchApi.all(s)),
    [query],
  );

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setQueryParam(draft.trim());
  };

  let items = data ?? [];
  if (inStockOnly) items = items.filter((p) => p.available_quantity > 0);
  if (sort === "price-asc") items = [...items].sort((a, b) => decimal(a.unit_price).cmp(b.unit_price));
  if (sort === "price-desc") items = [...items].sort((a, b) => decimal(b.unit_price).cmp(a.unit_price));

  const totalPages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const start = (currentPage - 1) * PAGE_SIZE;
  const pageItems = items.slice(start, start + PAGE_SIZE);

  const goToPage = (nextPage: number) => {
    setParams((current) => {
      const nextParams = new URLSearchParams(current);
      if (nextPage <= 1) nextParams.delete("page");
      else nextParams.set("page", String(nextPage));
      return nextParams;
    });
  };

  return (
    <div className="relative isolate landing-bubbles">
      <div className="mx-auto max-w-7xl px-4 pb-12 sm:px-6">
        <header className="mx-auto max-w-3xl py-10 text-center sm:py-14">
          <h1 className="break-words text-4xl font-medium leading-tight tracking-[-0.055em] sm:text-6xl">
            {query ? <>Results for <span className="landing-accent">“{query}”</span></> : <>Shop the <span className="landing-accent">marketplace</span></>}
          </h1>
          {!query && <p className="mt-3 text-base landing-muted sm:text-lg">Browse products from independent sellers.</p>}
          <form onSubmit={submit} role="search" className="mx-auto mt-6 flex max-w-xl items-center gap-2 rounded-full border landing-border landing-surface p-1.5 shadow-card focus-within:ring-2 focus-within:ring-brand-500/30 sm:p-2">
            <Icon name="search" size={19} className="ml-2 shrink-0 landing-accent sm:ml-3" />
            <input type="search" value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Search products" placeholder="Search for products" className="min-w-0 flex-1 bg-transparent px-1 py-2 text-sm landing-placeholder" />
            <button type="submit" className="shrink-0 rounded-full landing-secondary px-4 py-2.5 text-sm font-semibold transition-colors sm:px-6">Search</button>
          </form>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border landing-border landing-soft px-3 py-2.5 sm:px-4">
          <p role="status" className="basis-full text-sm landing-muted sm:mr-auto sm:basis-auto">
            {loading ? "Loading products…" : error ? "Products unavailable" : items.length ? `Showing ${start + 1}–${start + pageItems.length} of ${items.length} ${items.length === 1 ? "product" : "products"}` : "0 products"}
          </p>
          <label className="flex cursor-pointer items-center gap-2 rounded-full border landing-border landing-surface px-3 py-2 text-sm font-medium landing-hover">
            <input type="checkbox" checked={inStockOnly} onChange={(e) => setInStockOnly(e.target.checked)} className="h-4 w-4 accent-brand-600" />
            In stock only
          </label>
          <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort products" className="max-w-full rounded-full border landing-border landing-surface px-3 py-2 text-sm landing-text">
            <option value="relevance">Best match</option>
            <option value="price-asc">Price: low to high</option>
            <option value="price-desc">Price: high to low</option>
          </select>
        </div>

        <div className="mt-5">
          {error ? (
            <ErrorState message={error} onRetry={reload} />
          ) : loading ? (
            <div className="motion-enter grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4 lg:gap-5">
              {Array.from({ length: 8 }, (_, i) => (
                <Skeleton key={i} className="aspect-[4/5] rounded-3xl landing-soft" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <EmptyState
              icon="search"
              title={data?.length ? "No products match your filters" : query ? "Nothing matched" : "No products yet"}
              action={inStockOnly && data?.length ? <Button variant="outline" onClick={() => setInStockOnly(false)}>Show all stock levels</Button> : query ? <Button variant="outline" onClick={() => setQueryParam("")}>Clear search</Button> : undefined}
            >
              {data?.length ? "Turn off the stock filter to see more products." : query ? "Try a different word, or ask the AI assistant to help you find it." : "No products have been listed yet."}
            </EmptyState>
          ) : (
            <>
              <div className="motion-enter grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4 lg:gap-5">
                {pageItems.map((p) => (
                  <ProductCard key={p.sku} product={p} catalogue />
                ))}
              </div>
              {totalPages > 1 && (
                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                  <Button
                    variant="outline"
                    disabled={currentPage <= 1}
                    onClick={() => goToPage(currentPage - 1)}
                  >
                    Previous
                  </Button>
                  <p className="text-sm font-semibold landing-muted">
                    Page {currentPage} of {totalPages}
                  </p>
                  <Button
                    variant="outline"
                    disabled={currentPage >= totalPages}
                    onClick={() => goToPage(currentPage + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
