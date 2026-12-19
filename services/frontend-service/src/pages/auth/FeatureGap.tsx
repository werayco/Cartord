import { Link, useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { authApi } from "../../api/auth";

export function VerifyEmail() {
  const [params] = useSearchParams();
  const [message, setMessage] = useState("Verifying your email…");
  useEffect(() => {
    const token = params.get("token");
    if (!token) { setMessage("This verification link is missing or invalid."); return; }
    authApi.confirmVerification(token)
      .then(() => setMessage("Your email has been verified. You can now sign in and continue."))
      .catch(() => setMessage("This verification link is invalid or expired. Please request a new one from your profile."));
  }, [params]);
  return <div className="card space-y-4 p-6 text-center"><h1 className="text-2xl font-extrabold">Email verification</h1><p className="text-ink/70">{message}</p><Link to="/signin" className="inline-block font-semibold text-accent hover:underline">Go to sign in</Link></div>;
}
import { GapNotice } from "../../components/ui/feedback";
import { request } from "../../api/http";

interface Props {
  title: string;
  intro: string;
  gapTitle: string;
  gap: string;
}

function FeatureGap({ title, intro, gapTitle, gap }: Props) {
  return (
    <div className="card space-y-5 p-6 sm:p-8">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-ink/60">{intro}</p>
      </div>
      <GapNotice title={gapTitle}>{gap}</GapNotice>
      <Link to="/signin" className="inline-block text-sm font-semibold text-accent hover:underline">
        Back to sign in
      </Link>
    </div>
  );
}

export const ForgotPassword = () => (
  <PasswordResetForm />
);

function PasswordResetForm() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setLoading(true); setError(null); setMessage(null);
    try {
      const result = await request<{ message: string }>("auth", "/api/v1/auth/request-password-reset", { method: "POST", body: { email }, auth: false });
      setMessage(result.message);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to request a password reset."); }
    finally { setLoading(false); }
  };
  return <div className="card space-y-5 p-6 sm:p-8"><div><h1 className="text-2xl font-extrabold tracking-tight">Reset your password</h1><p className="mt-1 text-sm text-ink/60">Enter your email and we’ll send reset instructions if an account exists.</p></div><form onSubmit={submit} className="space-y-4"><label className="block text-sm font-semibold">Email address<input className="field mt-1.5" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></label><button disabled={loading} className="action-primary w-full rounded-full bg-brand-600 px-4 py-2.5 font-semibold text-white disabled:opacity-50">{loading ? "Sending…" : "Send reset link"}</button></form>{message && <p className="rounded-xl bg-brand-50 px-4 py-3 text-sm text-accent">{message}</p>}{error && <p className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}<Link to="/signin" className="inline-block text-sm font-semibold text-accent hover:underline">Back to sign in</Link></div>;
}

export const VerifyAccount = () => (
  <FeatureGap
    title="Verify your account"
    intro="Account verification isn't available yet."
    gapTitle="account verification"
    gap="No verification endpoint exists in the auth service. Add send-verification and confirm-verification routes and this screen can accept a code."
  />
);

export const MfaPage = () => (
  <FeatureGap
    title="Two-step verification"
    intro="MFA enrolment and verification aren't available yet."
    gapTitle="multi-factor authentication"
    gap="The auth service does not expose MFA enrol/verify routes today, and login has no challenge step. Once they exist, the login flow needs a second screen for the code."
  />
);
