import { request } from "./http";

export interface ShoppingPreferences {
  city?: string;
  email_updates?: boolean;
  newsletter?: boolean;
  categories: string[];
  frequent_products: string[];
  favorite_brands: string[];
  priorities: string[];
  shopping_style: "budget" | "value" | "premium" | "no_preference";
  discover_trending: boolean | null;
  recommendations: string[];
  budget_min: string | null;
  budget_max: string | null;
}
export interface PreferenceProfile {
  preferred_name: string;
  country: string;
  currency: string;
  preferences: ShoppingPreferences;
  onboarding_status: "not_started" | "in_progress" | "skipped" | "completed";
  current_step: number;
  schema_version: number;
  revision: number;
  completed_at: string | null;
}
export type PreferenceInput = Pick<PreferenceProfile, "preferred_name" | "country" | "currency" | "preferences" | "current_step"> & {
  onboarding_status: "in_progress" | "skipped" | "completed";
  expected_revision: number;
};
const path = "/api/v1/auth/buyer/preferences";
export const preferencesApi = {
  get: (signal?: AbortSignal) => request<PreferenceProfile>("auth", path, { signal }),
  save: (body: PreferenceInput) => request<PreferenceProfile>("auth", path, { method: "PUT", body }),
};

export const sellerPreferencesApi = {
  get: (signal?: AbortSignal) => request<PreferenceProfile>("auth", "/api/v1/auth/seller/preferences", { signal }),
  save: (body: PreferenceInput) => request<PreferenceProfile>("auth", "/api/v1/auth/seller/preferences", { method: "PUT", body }),
};
