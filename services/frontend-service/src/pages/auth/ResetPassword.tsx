import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Logo } from "../../components/Logo";
import { Button } from "../../components/ui/Button";
import { InlineError, InlineSuccess } from "../../components/ui/feedback";
import { Input } from "../../components/ui/Input";
import { request } from "../../api/http";

export function ResetPassword() {
  const [params, setParams] = useSearchParams();
  const [token] = useState(() => params.get("token") || "");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (password !== confirm) { setError("Passwords do not match."); return; }
    if (password.length < 8 || new TextEncoder().encode(password).length > 72) {
      setError("Use at least 8 characters and no more than 72 UTF-8 bytes.");
      return;
    }
    setLoading(true);
    try {
      const result = await request<{ message: string }>("auth", "/api/v1/auth/reset-password", {
        method: "POST", body: { token, new_password: password }, auth: false,
      });
      setSuccess(result.message);
      setPassword("");
      setConfirm("");
      setParams({}, { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to reset your password. Try again.");
    } finally { setLoading(false); }
  };

  return (
    <div className="signin-form w-full max-w-[25rem]">
      <header className="text-center">
        <div className="mb-7 flex justify-center"><Logo /></div>
        <h1 className="text-[clamp(1rem,5vw,1.75rem)] font-semibold tracking-tight">Choose a new password</h1>
        <p className="mt-2 text-sm text-ink/70">Enter and confirm your new password.</p>
      </header>
      <div className="mt-7 space-y-4">
        {success ? <InlineSuccess message={success} /> : !token ? (
          <InlineError message="This reset link is missing or invalid. Request a new one." />
        ) : (
          <form onSubmit={submit} className="space-y-4">
            <Input label="New password" icon="lock" name="new-password" type="password" autoComplete="new-password" placeholder="Enter your new password" required minLength={8} maxLength={72} value={password} onChange={e => setPassword(e.target.value)} />
            <Input label="Confirm password" icon="lock" name="confirm-password" type="password" autoComplete="new-password" placeholder="Confirm your new password" required minLength={8} maxLength={72} value={confirm} onChange={e => setConfirm(e.target.value)} />
            <InlineError message={error} />
            <Button type="submit" loading={loading} className="auth-submit w-full !rounded-lg">{loading ? "Resetting..." : "Reset password"}</Button>
          </form>
        )}
        <div className="text-center text-sm">
          <Link to={success ? "/signin" : "/forgot-password"} className="font-bold text-ink/70 hover:underline">{success ? "Sign in" : "Request a new reset link"}</Link>
        </div>
      </div>
    </div>
  );
}
