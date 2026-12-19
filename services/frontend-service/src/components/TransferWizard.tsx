import { useEffect, useState } from "react";
import { request, ApiError } from "../api/http";
import { Button } from "./ui/Button";

export function TransferWizard({ close, completed }: { close: () => void; completed: () => void }) {
  const [step, setStep] = useState("details");
  const [recipient, setRecipient] = useState("");
  const [amount, setAmount] = useState("");
  const [otp, setOtp] = useState("");
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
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
    setBusy(true); setError("");
    try {
      if (step === "details") {
        const found = await request("auth", "/api/v1/auth/buyer/recipient", { query: { query: recipient.trim() } }) as { name: string; username: string };
        setName(`${found.name} (@${found.username})`); setStep("review");
      } else if (step === "review") {
        const result = await request("auth", "/api/v1/auth/transfers", { method: "POST", body: { recipient: recipient.trim(), amount } }) as { id: string };
        setId(result.id); setStep("otp");
      } else if (step === "otp") {
        await request("auth", `/api/v1/auth/transfers/${id}/verify-otp`, { method: "POST", body: { otp } });
        setStep("processing");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Transfer request failed"); }
    finally { setBusy(false); }
  }
  return <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/50 p-4" role="dialog" aria-modal="true" aria-label="Transfer money">
    <form className="w-full max-w-md space-y-5 rounded-2xl bg-surface p-6 shadow-xl" onSubmit={e => { e.preventDefault(); void advance(); }}>
      <h2 className="text-xl font-semibold">Transfer money</h2>
      {error && <p role="alert" className="text-red-500">{error}</p>}
      {step === "details" && <><label className="block">Username or email<input autoFocus required value={recipient} onChange={e => setRecipient(e.target.value)} className="mt-2 w-full rounded-lg border bg-transparent p-2" /></label><label className="block">Amount (NGN)<input required type="number" min="0.01" max="1000000" step="0.01" value={amount} onChange={e => setAmount(e.target.value)} className="mt-2 w-full rounded-lg border bg-transparent p-2" /></label></>}
      {step === "review" && <p>Send NGN {amount} to <strong>{name}</strong>?</p>}
      {step === "otp" && <label className="block">Your verification email has been queued. Enter the six-digit code.<input autoFocus required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={e => setOtp(e.target.value)} className="mt-3 w-full rounded-lg border bg-transparent p-2" /></label>}
      {step === "processing" && <div role="status" className="text-center"><div className="mx-auto mb-4 h-16 w-16 animate-spin rounded-full border-4 border-ink/20 border-t-current" />Processing transfer. Waiting for payment confirmation.</div>}
      {step === "completed" && <p role="status">100% — Transfer completed. Reference: {id}</p>}
      {step === "failed" && <p role="alert">Transfer failed: insufficient balance or wallet unavailable.</p>}
      <div className="flex justify-end gap-3"><Button disabled={busy} onClick={close}>Close</Button>{["details", "review", "otp"].includes(step) && <Button type="submit" loading={busy}>{step === "details" ? "Review transfer" : step === "review" ? "Confirm transfer" : "Verify OTP"}</Button>}</div>
    </form>
  </div>;
}
