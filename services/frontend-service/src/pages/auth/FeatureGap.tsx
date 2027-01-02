import { Logo } from "../../components/Logo";
import { Input } from "../../components/ui/Input";
import { Button } from "../../components/ui/Button";
import { InlineError, InlineSuccess } from "../../components/ui/feedback";
import { RoleTabs } from "./SignIn";
import { Link, useSearchParams, useOutletContext } from "react-router-dom";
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
  const { loginRole: role, setLoginRole: setRole } = useOutletContext<{ loginRole: "buyer" | "seller"; setLoginRole: (role: "buyer" | "seller") => void }>();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setLoading(true); setError(null); setMessage(null);
    try {
      const result = await request<{ message: string }>("auth", "/api/v1/auth/request-password-reset", { method: "POST", body: { email, role }, auth: false });
      setMessage(result.message);
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to request a password reset."); }
    finally { setLoading(false); }
  };
  return (
    <div className="signin-form w-full max-w-[25rem]">
      <header className="text-center">
        <div className="mb-7 flex justify-center"><Logo /></div>
        <h1 className="text-[clamp(1rem,5vw,1.75rem)] font-semibold tracking-tight">Reset your password</h1>
        <p className="mt-2 text-sm text-ink/70">Enter your email and we will send reset instructions if an account exists.</p>
      </header>
      <div className="mt-7 space-y-4">
        <RoleTabs value={role} onChange={setRole} options={[{ id: "buyer", label: "Buyer" }, { id: "seller", label: "Seller" }]} />
        <form onSubmit={submit} className="space-y-4">
          <Input label="Email address" icon="mail" name="email" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" />
          <InlineError message={error} />
          <InlineSuccess message={message} />
          <Button type="submit" loading={loading} className="auth-submit w-full !rounded-lg">{loading ? "Sending..." : "Send reset link"}</Button>
        </form>
        <div className="text-center text-sm"><Link to="/signin" className="font-bold text-ink/70 hover:underline">Back to sign in</Link></div>
      </div>
    </div>
  );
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
