import { request } from "./http";

export interface OrderItem {
  sku: string;
  item_name: string;
  item_quantity: number;
  item_amount: number;
}

export interface OrderResult {
  order_id: string;
  quantity: number;
  unit_price: number | null;
  total_amount: number;
  order_items: OrderItem[];
  status: string;
}

export interface CustomerOrder {
  id: string;
  sku: string | null;
  quantity: number;
  unit_price: number | null;
  total_amount: number;
  order_items: OrderItem[];
  status: string;
  created_at: string | null;
}

export interface OrderSummary {
  message: string;
  status: string;
  error?: string;
  total_orders?: number;
  delivered_orders?: number;
  total_spend?: number;
  orders?: CustomerOrder[];
}

export const ordersApi = {
  place: (idempotencyKey: string, items: { sku: string; quantity: number }[]) =>
    request<OrderResult[]>("order", `/api/v1/order/place/${encodeURIComponent(idempotencyKey)}`, {
      method: "POST",
      body: items,
    }),
  summary: (signal?: AbortSignal) =>
    request<OrderSummary>("order", "/api/v1/order/summary", { signal }),
  adminStatistics: (period: string) =>
    request("order", "/api/v1/order/admin/statistics", { query: { period } }),
  adminFailedStatistics: (period: string) =>
    request("order", "/api/v1/order/admin/failed-statistics", { query: { period } }),
};
