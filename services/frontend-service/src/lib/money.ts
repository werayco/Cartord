import Decimal from "decimal.js";

Decimal.set({ precision: 40, rounding: Decimal.ROUND_HALF_UP });
export type MoneyInput = string | Decimal | number | null | undefined;

// Numbers are accepted only for legacy API/local-storage compatibility. All new
// money contracts use decimal strings; arithmetic never uses Number/parseFloat.
export function decimal(value: MoneyInput): Decimal {
  const result = new Decimal(value == null ? "0" : String(value));
  if (!result.isFinite()) throw new Error("Invalid monetary amount");
  return result;
}

export function amount(value: MoneyInput): string { return decimal(value).toFixed(2); }
export function multiply(value: MoneyInput, quantity: number): string { return decimal(value).times(quantity).toFixed(2); }
export function sum(values: MoneyInput[]): string { return values.reduce<Decimal>((a, b) => a.plus(decimal(b)), new Decimal(0)).toFixed(2); }

export interface RateSnapshot {
  base: string;
  quote: string;
  available: boolean;
  rate: string | null;
  expires_at: string | null;
}

export function usableRate(rate: RateSnapshot | null, now = Date.now()): boolean {
  try {
    return !!rate && rate.base === "USD" && rate.quote === "NGN" && rate.available
      && typeof rate.rate === "string" && decimal(rate.rate).gt(0)
      && !!rate.expires_at && now <= Date.parse(rate.expires_at);
  } catch { return false; }
}

export function formatNgn(value: MoneyInput): string {
  return `NGN ${amount(value).replace(/\B(?=(\d{3})+(?!\d))/g, ",")}`;
}

export function displayMoney(value: MoneyInput, currency: string, rate: RateSnapshot | null, now = Date.now()): string {
  const ngn = formatNgn(value);
  if (currency !== "USD" || !usableRate(rate, now)) return ngn;
  const [whole, fraction] = decimal(value).div(rate!.rate!).toFixed(4).split(".");
  return `USD ${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${fraction}`;
}
