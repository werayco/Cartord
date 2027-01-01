import { Link } from "react-router-dom";
import { useEffect } from "react";
import { useShop } from "../../context/ShopContext";
import { ProductCard } from "../../components/ProductCard";
import { PageHeader } from "../../components/ui/StatCard";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/feedback";

export default function Wishlist() {
  const { wishlist, wishlistLoading, wishlistError, reloadWishlist } = useShop();
  useEffect(() => { reloadWishlist(); }, [reloadWishlist]);
  return (
    <>
      <PageHeader title="Wishlist" subtitle="Products you've saved." />
      {wishlistError && <div className="mb-4"><ErrorState message={wishlistError} onRetry={reloadWishlist} /></div>}
      {wishlistLoading ? <Skeleton className="h-48" /> : wishlist.length === 0 ? (
        <EmptyState icon="heart" title="Nothing saved yet" action={<Link to="/shop" className="text-sm font-semibold text-accent hover:underline">Browse products</Link>}>
          Tap the heart on any product to keep it here.
        </EmptyState>
      ) : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
          {wishlist.map((p) => <ProductCard key={p.sku} product={p} />)}
        </div>
      )}
    </>
  );
}
