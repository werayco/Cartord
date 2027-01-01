import { useCurrency } from "../context/CurrencyContext";
import type { MoneyInput } from "../lib/money";

export function MoneyDisplay({ value }: { value: MoneyInput }) {
  const format = useCurrency();
  return <span>{format(value)}</span>;
}
