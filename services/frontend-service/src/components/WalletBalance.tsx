import { useEffect, useState } from "react";
import type { Wallet } from "../api/types";
import { amount, formatNgn } from "../lib/money";

// Format the server's result only; never convert the wallet again in the browser.
export function WalletBalance({ wallet, currency }: { wallet: Wallet | null | undefined; currency: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const display = wallet?.display;
  const ngn = formatNgn(wallet?.balance);
  if (currency !== "USD" || display?.currency !== "USD" || !display.expires_at
      || Date.parse(display.expires_at) < Math.max(now, Date.now()) || !Number.isFinite(Date.parse(display.expires_at))) return <>{ngn}</>;
  return <>USD {amount(display.amount).replace(/\B(?=(\d{3})+(?!\d))/g, ",")}</>;
}
