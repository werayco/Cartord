import { multiply, sum } from "../lib/money";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { wishlistApi } from "../api/wishlist";
import { errorMessage } from "../api/http";
import type { Product } from "../api/types";
import { usePersisted } from "../hooks/usePersisted";
import { uid } from "../lib/uid";
import { useAuth } from "./AuthContext";

export interface CartLine {
  sku: string;
  name: string;
  unit_price: string;
  max: number;
  quantity: number;
  key: string;
}

export interface LocalOrder {
  id: string;
  sku: string;
  name: string;
  quantity: number;
  total: string;
  placedAt: string;
}

interface ShopValue {
  cart: CartLine[];
  cartCount: number;
  cartTotal: string;
  addToCart: (p: Product, qty?: number) => void;
  setQty: (sku: string, qty: number) => void;
  removeLine: (sku: string) => void;
  completeLine: (sku: string, order: LocalOrder) => void;
  completeCheckout: (skus: string[], order: LocalOrder) => void;
  wishlist: Product[];
  wishlistLoading: boolean;
  wishlistError: string;
  reloadWishlist: () => void;
  toggleWish: (p: Product) => void;
  isWished: (sku: string) => boolean;
  recent: Product[];
  pushRecent: (p: Product) => void;
  orders: LocalOrder[];
}

const Ctx = createContext<ShopValue | null>(null);

export function ShopProvider({ children }: { children: ReactNode }) {
  const { user, role, status } = useAuth();
  const scope = user?.username ? `cartord.${user.username}` : null;
  const [cart, setCart] = usePersisted<CartLine[]>(scope && `${scope}.cart`, []);
  const [wishlist, setWishlist] = useState<Product[]>([]);
  const [wishlistLoading, setWishlistLoading] = useState(true);
  const [wishlistError, setWishlistError] = useState("");
  const [wishlistRevision, setWishlistRevision] = useState(0);
  const wishlistGeneration = useRef(0);
  const wishlistBusy = useRef(new Set<string>());
  const reloadWishlist = useCallback(() => setWishlistRevision((revision) => revision + 1), []);
  useEffect(() => {
    const generation = ++wishlistGeneration.current;
    const controller = new AbortController();
    wishlistBusy.current.clear();
    setWishlist([]);
    setWishlistError("");
    if (status !== "authed" || role !== "buyer" || !scope) {
      setWishlistLoading(false);
      return () => { ++wishlistGeneration.current; controller.abort(); };
    }
    setWishlistLoading(true);
    wishlistApi.list(controller.signal).then((products) => {
      if (generation === wishlistGeneration.current) setWishlist(products);
    }).catch((error) => {
      if (generation === wishlistGeneration.current && !controller.signal.aborted) setWishlistError(errorMessage(error));
    }).finally(() => {
      if (generation === wishlistGeneration.current) setWishlistLoading(false);
    });
    return () => { ++wishlistGeneration.current; controller.abort(); };
  }, [scope, role, status, wishlistRevision]);
  const [recent, setRecent] = usePersisted<Product[]>(scope && `${scope}.recent`, []);
  const [orders, setOrders] = usePersisted<LocalOrder[]>(scope && `${scope}.orders`, []);

  const addToCart = useCallback(
    (p: Product, qty = 1) =>
      setCart((lines) => {
        const max = Math.max(0, p.available_quantity);
        const existing = lines.find((l) => l.sku === p.sku);
        if (existing) {
          return lines.map((l) =>
            l.sku === p.sku
              ? { ...l, max, quantity: Math.min(max || l.quantity + qty, l.quantity + qty), key: uid() }
              : l,
          );
        }
        return [
          ...lines,
          { sku: p.sku, name: p.name, unit_price: p.unit_price, max, quantity: Math.min(qty, max || qty), key: uid() },
        ];
      }),
    [setCart],
  );

  const setQty = useCallback(
    (sku: string, qty: number) =>
      setCart((lines) =>
        lines.map((l) => (l.sku === sku ? { ...l, quantity: Math.max(1, Math.min(qty, l.max || qty)), key: uid() } : l)),
      ),
    [setCart],
  );

  const removeLine = useCallback((sku: string) => setCart((l) => l.filter((x) => x.sku !== sku)), [setCart]);

  const completeLine = useCallback(
    (sku: string, order: LocalOrder) => {
      setCart((l) => l.filter((x) => x.sku !== sku));
      setOrders((o) => [order, ...o].slice(0, 100));
    },
    [setCart, setOrders],
  );

  const completeCheckout = useCallback(
    (skus: string[], order: LocalOrder) => {
      setCart((lines) => lines.filter((line) => !skus.includes(line.sku)));
      setOrders((previous) => [order, ...previous.filter((item) => item.id !== order.id)].slice(0, 100));
    },
    [setCart, setOrders],
  );

  const toggleWish = useCallback(
    async (p: Product) => {
      if (status !== "authed" || role !== "buyer") {
        setWishlistError("Sign in as a buyer to save products.");
        return;
      }
      if (wishlistLoading || wishlistBusy.current.has(p.sku)) return;
      const generation = wishlistGeneration.current;
      const removing = wishlist.some((item) => item.sku === p.sku);
      wishlistBusy.current.add(p.sku);
      setWishlistError("");
      try {
        if (removing) await wishlistApi.remove(p.sku);
        else await wishlistApi.save(p.sku);
        if (generation === wishlistGeneration.current) setWishlist((items) => removing ? items.filter((item) => item.sku !== p.sku) : [p, ...items.filter((item) => item.sku !== p.sku)]);
      } catch (error) {
        if (generation === wishlistGeneration.current) setWishlistError(errorMessage(error));
      } finally {
        if (generation === wishlistGeneration.current) wishlistBusy.current.delete(p.sku);
      }
    },
    [wishlist, wishlistLoading, role, status],
  );

  const pushRecent = useCallback(
    (p: Product) => setRecent((r) => [p, ...r.filter((x) => x.sku !== p.sku)].slice(0, 12)),
    [setRecent],
  );

  const value = useMemo<ShopValue>(
    () => ({
      cart,
      cartCount: cart.reduce((n, l) => n + l.quantity, 0),
      cartTotal: sum(cart.map(l => multiply(l.unit_price, l.quantity))),
      addToCart,
      setQty,
      removeLine,
      completeLine,
      completeCheckout,
      wishlist,
      wishlistLoading,
      wishlistError,
      reloadWishlist,
      toggleWish,
      isWished: (sku) => wishlist.some((x) => x.sku === sku),
      recent,
      pushRecent,
      orders,
    }),
    [cart, wishlist, wishlistLoading, wishlistError, reloadWishlist, recent, orders, addToCart, setQty, removeLine, completeLine, completeCheckout, toggleWish, pushRecent],
  );

  return <Ctx.Provider value={value}>{children}{wishlistError && <div role="alert" className="card fixed bottom-6 left-6 z-50 max-w-sm border border-red-300 p-4 text-sm">{wishlistError}<button type="button" onClick={() => setWishlistError("")} className="ml-3 font-semibold underline">Dismiss</button></div>}</Ctx.Provider>;
}

export function useShop(): ShopValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useShop must be used inside <ShopProvider>");
  return v;
}
