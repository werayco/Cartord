import { request } from "./http";
import { normalizeWallet, type Role, type Wallet } from "./types";

export const paymentsApi = {
  transferStatus: (id: string) => request("payment", `/api/v1/wallets/transfers/${encodeURIComponent(id)}`),
  async wallet(role: Role, displayCurrency = "NGN"): Promise<Wallet> {
    const kind = role === "seller" ? "seller" : "buyer";
    return normalizeWallet(await request("payment", `/api/v1/wallets/${kind}`, {
      query: kind === "buyer" ? { display_currency: displayCurrency === "USD" ? "USD" : "NGN" } : undefined,
    }));
  },
};
