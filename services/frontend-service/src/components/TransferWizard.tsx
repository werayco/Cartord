import { useEffect, useRef, useState } from "react";
import { request, ApiError } from "../api/http";
import { Button } from "./ui/Button";
import { useOnboarding } from "../context/OnboardingContext";
import { formatNgn, amount as formatAmount } from "../lib/money";
import { Icon } from "./ui/Icon";
import type { Wallet } from "../api/types";
import { transferBalanceIssue } from "../lib/transferBalance";

interface TransferQuote { id: string; status: string; quote_id: string; amount: string; currency: string; amount_ngn: string; rate: string; expires_at: string }

export function TransferWizard({ close, completed, wallet }: { close: () => void; completed: () => void; wallet: Wallet | null }) {
  const [step, setStep] = useState("details");
  const [recipient, setRecipient] = useState("");
  const [amount, setAmount] = useState("");
  const [otp, setOtp] = useState("");
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const { profile } = useOnboarding();
  const currency = profile?.currency === "USD" ? "USD" : "NGN";
  const [quote, setQuote] = useState<TransferQuote | null>(null);
  const [now, setNow] = useState(Date.now());
  const submitting = useRef(false);
  const requestId = useRef(crypto.randomUUID());
  const expired = !!quote && now >= Date.parse(quote.expires_at);
  const balanceIssue = ["details", "review"].includes(step)
    ? transferBalanceIssue(wallet, amount, currency, step === "review" ? quote?.amount_ngn : undefined, now) : null;
  const balanceMessage = balanceIssue === "insufficient" ? "Insufficient balance" : balanceIssue === "unavailable" ? "Balance unavailable. Refresh your wallet and try again." : "";
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copyMessage, setCopyMessage] = useState("");
  async function copyReference() {
    try {
      await navigator.clipboard.writeText(id);
      setCopyMessage("Reference number copied!");
    } catch {
      setCopyMessage("Couldn't copy automatically. Please select and copy the reference number.");
    }
  }
  useEffect(() => {
    if (step !== "processing") return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const result = await request("payment", `/api/v1/wallets/transfers/${id}`) as { status: string };
        if (stopped) return;
        if (["completed", "failed"].includes(result.status)) {
          setStep(result.status);
          if (result.status === "completed") completed();
          return;
        }
      } catch (e) {
        if (!stopped && !(e instanceof ApiError && e.status === 404)) setError("Status unavailable. Checking again; do not submit another transfer.");
      }
      if (!stopped) timer = setTimeout(poll, 2500);
    };
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [step, id]);
  async function advance() {
    if (submitting.current) return;
    if (balanceIssue) return;
    submitting.current = true;
    setBusy(true); setError("");
    try {
      if (step === "details") {
        const result = await request("auth", "/api/v1/auth/buyer/recipients", { query: { query: recipient.trim() } }) as { response: { id: string; name: string; username: string }[] };
        if (result.response.length !== 1) throw new Error("Enter the recipient's exact username or email.");
        const found = result.response[0];
        const quoted = await request<TransferQuote>("payment", "/api/v1/wallets/transfers", {
          method: "POST", body: { recipient_id: found.id, recipient_name: found.name, amount, currency, idempotency_key: requestId.current },
        });
        setQuote(quoted); setId(quoted.id); setNow(Date.now());
        setName(`${found.name} (@${found.username})`); setStep("review");
      } else if (step === "review") {
        if (!quote || Date.now() >= Date.parse(quote.expires_at)) throw new Error("Quote expired. Review a new quote.");
        const result = await request("payment", `/api/v1/wallets/transfers/${quote.id}/confirm`, { method: "POST" }) as { id: string; status: string };
        setId(result.id);
        setStep(["processing", "completed", "failed"].includes(result.status) ? result.status : result.status === "cancelled" ? "failed" : "otp");
        if (result.status === "completed") completed();
      } else if (step === "otp") {
        await request("payment", `/api/v1/wallets/transfers/${id}/verify-otp`, { method: "POST", body: { otp } });
        setStep("processing");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Transfer request failed"); }
    finally { submitting.current = false; setBusy(false); }
  }
  return <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/50 p-4" role="dialog" aria-modal="true" aria-label="Transfer money">
    <form className="w-full max-w-md space-y-5 rounded-2xl bg-surface p-6 shadow-xl" onSubmit={e => { e.preventDefault(); void advance(); }}>
      <h2 className="text-xl font-semibold">Transfer money</h2>
      {error && <p role="alert" className="text-red-500">{error}</p>}
      {balanceMessage && <p role="alert" className="text-red-500">{balanceMessage}</p>}
      {step === "details" && <><label className="block">Username or email<input autoFocus required value={recipient} onChange={e => { requestId.current = crypto.randomUUID(); setRecipient(e.target.value); }} className="mt-2 w-full rounded-lg border bg-transparent p-2" /></label><label className="block">Amount ({currency})<input required type="number" min="0.01" max="1000000" step="0.01" value={amount} onChange={e => { requestId.current = crypto.randomUUID(); setAmount(e.target.value); }} className="mt-2 w-full rounded-lg border bg-transparent p-2" /></label></>}
      {step === "review" && quote && <div className="space-y-2"><p>Send {quote.currency} {formatAmount(quote.amount)} to <strong>{name}</strong>?</p><p>Debit: {formatNgn(quote.amount_ngn)}</p><p className="text-sm">Expires {new Date(quote.expires_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</p></div>}
      {expired && ["review", "otp"].includes(step) && <p role="alert">This quote has expired. Review a new quote before transferring.</p>}
      {step === "otp" && <label className="block">We've sent a one-time password (OTP) to your email. Please check your spam or junk folder if you don't see it.<input autoFocus required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={e => setOtp(e.target.value)} className="mt-3 w-full rounded-lg border bg-transparent p-2" /></label>}
      {step === "processing" && <div role="status" className="text-center"><div className="mx-auto mb-4 h-16 w-16 animate-spin rounded-full border-4 border-ink/20 border-t-current" />Processing transfer. Waiting for payment confirmation.</div>}
      {step === "completed" && <div className="space-y-2">
        <p role="status">All done! Your transfer went through. Here's your reference number:</p>
        <div className="flex items-center gap-2">
          <span className="min-w-0 select-text break-all">{id}</span>
          <Button variant="ghost" className="shrink-0" aria-label="Copy reference number" title="Copy reference number" onClick={() => void copyReference()}>
            <Icon name="clipboard" />
          </Button>
        </div>
        <p role="status" className="text-sm">{copyMessage}</p>
      </div>}
      {step === "failed" && <p role="alert">Transfer failed: insufficient balance or wallet unavailable.</p>}
      <div className="flex flex-nowrap items-stretch justify-end gap-2">
        {["review", "otp"].includes(step) && (step === "review" || expired) && <Button className="min-w-0 flex-1 px-2 text-xs sm:flex-none sm:px-4 sm:text-sm" disabled={busy} onClick={() => { requestId.current = crypto.randomUUID(); setQuote(null); setOtp(""); setId(""); setError(""); setStep("details"); }}>{expired ? "Review new quote" : "Edit"}</Button>}
        <Button className="min-w-0 flex-1 px-2 text-xs sm:flex-none sm:px-4 sm:text-sm" disabled={busy} onClick={close}>Close</Button>
        {["details", "review", "otp"].includes(step) && <Button className="min-w-0 flex-1 px-2 text-xs sm:flex-none sm:px-4 sm:text-sm" type="submit" loading={busy} disabled={!!balanceIssue || (expired && step !== "details")}>{step === "details" ? "Review" : step === "review" ? "Confirm" : "Verify OTP"}</Button>}
      </div>
    </form>
  </div>;
}
