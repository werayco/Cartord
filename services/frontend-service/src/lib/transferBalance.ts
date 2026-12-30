import type { Wallet } from "../api/types";
import { decimal } from "./money";

export function transferBalanceIssue(wallet: Wallet | null, input: string, currency: string, quotedNgn?: string, now = Date.now()): "insufficient" | "unavailable" | null {
  if (!input.trim()) return null;
  if (!wallet) return "unavailable";
  try {
    if (quotedNgn !== undefined) return decimal(quotedNgn).gt(decimal(wallet.balance)) ? "insufficient" : null;
    if (currency === "NGN") return decimal(input).gt(decimal(wallet.balance)) ? "insufficient" : null;
    const display = wallet.display;
    if (display?.currency !== currency || !display.expires_at || !(Date.parse(display.expires_at) > now)) return "unavailable";
    return decimal(input).gt(decimal(display.amount)) ? "insufficient" : null;
  } catch { return "unavailable"; }
}
