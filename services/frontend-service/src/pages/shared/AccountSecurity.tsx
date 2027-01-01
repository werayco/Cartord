import { useState, type FormEvent } from "react";
import { authApi } from "../../api/auth";
import { errorMessage } from "../../api/http";
import { useAuth } from "../../context/AuthContext";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { InlineError, InlineSuccess } from "../../components/ui/feedback";
import { hasErrors, minLength, required, type Errors } from "../../lib/validate";

export function ChangePasswordCard({ title = "Password" }: { title?: string }) {
  const { role, user } = useAuth();
  const [oldPw, setOld] = useState("");
  const [newPw, setNew] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [msg, setMsg] = useState<{ ok?: string; err?: string }>({});
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next: Errors = {
      old: required(oldPw, "Current password"),
      new: required(newPw, "New password") ?? minLength(newPw, 8, "New password"),
      confirm: confirm === newPw ? undefined : "Passwords don't match",
    };
    setErrors(next);
    if (hasErrors(next) || !role) return;
    setBusy(true);
    setMsg({});
    try {
      await authApi.changePassword(role, oldPw, newPw);
      setMsg({ ok: "Password updated." });
      setOld("");
      setNew("");
      setConfirm("");
    } catch (err) {
      setMsg({ err: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form name="change-password" onSubmit={submit} className="card space-y-4 p-6" noValidate>
      <div><h2 className="text-base font-semibold">{title}</h2><p className="mt-1 text-xs text-ink/60">Keep your account secure with a strong password.</p></div>
      <input type="text" name="username" autoComplete="username" value={user?.username ?? ""} readOnly tabIndex={-1} aria-hidden="true" className="sr-only" />
      <Input name="current-password" label="Current password" type="password" autoComplete="current-password" value={oldPw} onChange={(e) => setOld(e.target.value)} error={errors.old} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Input name="new-password" label="New password" type="password" autoComplete="new-password" value={newPw} onChange={(e) => setNew(e.target.value)} error={errors.new} />
        <Input name="confirm-password" label="Confirm new password" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} error={errors.confirm} />
      </div>
      <InlineError message={msg.err} />
      <InlineSuccess message={msg.ok} />
      <Button type="submit" loading={busy}>Update password</Button>
    </form>
  );
}
