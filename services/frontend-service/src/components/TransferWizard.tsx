import { useEffect, useState } from "react";
import { request, ApiError } from "../api/http";
import { Button } from "./ui/Button";
import { Icon } from "./ui/Icon";

function transferRequestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function TransferWizard({ close, completed }: { close: () => void; completed: () => void }) {
  const [step, setStep] = useState("details");
  const [recipient, setRecipient] = useState("");
  const [amount, setAmount] = useState("");
  const [otp, setOtp] = useState("");
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [recipientId, setRecipientId] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [idempotencyKey] = useState(transferRequestId);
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
    setBusy(true); setError("");
    try {
      if (step === "details") {
        const result = await request("auth", "/api/v1/auth/buyer/recipients", { query: { query: recipient.trim() } }) as { response: { id: string; name: string; username: string }[] };
        if (result.response.length !== 1) throw new Error("Enter the recipient's exact username or email.");
        const found = result.response[0];
        setRecipientId(found.id);
        setRecipientName(found.name);
        setName(`${found.name} (@${found.username})`); setStep("review");
      } else if (step === "review") {
        const result = await request("payment", "/api/v1/wallets/transfers", { method: "POST", body: { recipient_id: recipientId, recipient_name: recipientName, amount, idempotency_key: idempotencyKey } }) as { id: string };
        setId(result.id); setStep("otp");
      } else if (step === "otp") {
        await request("payment", `/api/v1/wallets/transfers/${id}/verify-otp`, { method: "POST", body: { otp } });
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
      <div className="flex justify-end gap-3"><Button disabled={busy} onClick={close}>Close</Button>{["details", "review", "otp"].includes(step) && <Button type="submit" loading={busy}>{step === "details" ? "Review transfer" : step === "review" ? "Confirm transfer" : "Verify OTP"}</Button>}</div>
    </form>
  </div>;
}
