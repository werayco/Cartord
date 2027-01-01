import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { request } from "../api/http";
import { displayMoney, type MoneyInput, type RateSnapshot } from "../lib/money";
import { useOnboarding } from "./OnboardingContext";
import { useAuth } from "./AuthContext";

const Context = createContext<(value: MoneyInput) => string>(value => displayMoney(value, "NGN", null));
export const useCurrency = () => useContext(Context);

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const { profile } = useOnboarding();
  const { status, user } = useAuth();
  const currency = status === "authed" && profile?.currency === "USD" ? "USD" : "NGN";
  const [rate, setRate] = useState<RateSnapshot | null>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    setRate(null);
    if (currency !== "USD") return;
    const controller = new AbortController();
    const refresh = () => request<RateSnapshot>("payment", "/api/v1/exchange-rates", { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setRate(value); })
      .catch(() => { if (!controller.signal.aborted) setRate(null); });
    void refresh();
    const interval = window.setInterval(refresh, 300000);
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    const focus = () => { setNow(Date.now()); void refresh(); };
    window.addEventListener("focus", focus);
    return () => { controller.abort(); clearInterval(interval); clearInterval(tick); window.removeEventListener("focus", focus); };
  }, [currency, user?.username]);
  return <Context.Provider value={value => displayMoney(value, currency, rate, Math.max(now, Date.now()))}>{children}</Context.Provider>;
}
