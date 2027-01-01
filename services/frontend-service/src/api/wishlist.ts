import { request } from "./http";
import { normalizeProduct } from "./types";

const path = "/api/v1/inventory/wishlist";
export const wishlistApi = {
  async list(signal?: AbortSignal) {
    const rows = await request<{ product: unknown }[]>("inventory", path, { signal });
    return rows.map((row) => normalizeProduct(row.product));
  },
  save: (sku: string) => request("inventory", `${path}/${encodeURIComponent(sku)}`, { method: "PUT" }),
  remove: (sku: string) => request("inventory", `${path}/${encodeURIComponent(sku)}`, { method: "DELETE" }),
};
