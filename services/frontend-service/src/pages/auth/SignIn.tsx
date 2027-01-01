import { Logo } from "../../components/Logo";
import { useState, type CSSProperties, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useOutletContext } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { errorMessage } from "../../api/http";
import type { Role } from "../../api/types";
import { Input } from "../../components/ui/Input";
import { Button } from "../../components/ui/Button";
import { Icon } from "../../components/ui/Icon";
import { InlineError, InlineSuccess } from "../../components/ui/feedback";
import { homeFor } from "../../lib/routes";
import { required, hasErrors, type Errors } from "../../lib/validate";
import { config } from "../../config/env";

type LoginRole = Exclude<Role, "admin">;

const roles: Array<{ id: LoginRole; label: string }> = [
  { id: "buyer", label: "Buyer" },
  { id: "seller", label: "Seller" },
];

function getRedirectTarget(value: unknown): string | null {
  let target: string | null = null;
  if (typeof value === "string") {
    target = value;
  } else if (value && typeof value === "object") {
    const location = value as Record<string, unknown>;
    if (typeof location.pathname === "string") {
      target = `${location.pathname}${typeof location.search === "string" ? location.search : ""}${typeof location.hash === "string" ? location.hash : ""}`;
    }
  }

  if (!target || !target.startsWith("/") || target.startsWith("//")) return null;
  if (target.split(/[?#]/, 1)[0] === "/signin") return null;
  return target;
}

export function RoleTabs<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T;
  onChange: (v: T) => void;
  options: Array<{ id: T; label: string }>;
}) {
  const activeIndex = Math.max(0, options.findIndex((option) => option.id === value));

  return (
    <div
      role="tablist"
      className="role-tabs relative grid rounded-full border border-ink/10 bg-cream p-1"
      style={{
        gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`,
        "--role-count": options.length,
        "--role-index": activeIndex,
      } as CSSProperties}
    >
      <span className="role-tabs__indicator" aria-hidden="true" />
      {options.map((o) => (
        <button
          key={o.id}
          role="tab"
          type="button"
          aria-selected={value === o.id}
          onClick={() => onChange(o.id)}
          className={`relative z-[1] rounded-full py-2 text-sm font-semibold transition-colors ${value === o.id ? "text-ink" : "text-ink/70 hover:text-ink"}`}
        >
          {(o.id === "buyer" || o.id === "seller") && <Icon name={o.id === "buyer" ? "cart" : "store"} size={15} className="mr-2 inline-block" />}{o.label}
        </button>
      ))}
    </div>
  );
}

export default function SignIn() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state ?? {}) as { from?: unknown; notice?: string };

  const { loginRole: role, setLoginRole: setRole } = useOutletContext<{ loginRole: LoginRole; setLoginRole: (role: LoginRole) => void }>();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const continueWithGoogle = () => {
    window.location.assign(`${config.services.auth}/api/v1/auth/google/login?role=${role}`);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next: Errors = { username: required(username, "Username"), password: required(password, "Password") };
    setErrors(next);
    if (hasErrors(next)) return;
    setBusy(true);
    setApiError(null);
    try {
      const resolved = await login(role, username.trim(), password, remember);
      const redirect =
        getRedirectTarget(state.from) ??
        getRedirectTarget(new URLSearchParams(location.search).get("redirect"));
      navigate(redirect ?? (resolved === "buyer" ? "/shop" : homeFor(resolved)), { replace: true });
    } catch (err) {
      setApiError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="signin-form w-full max-w-[25rem]">
      <header className="text-center"><div className="mb-7 flex justify-center"><Logo /></div>
        <h1 className="whitespace-nowrap text-[clamp(1rem,5vw,1.75rem)] font-semibold tracking-tight">Welcome back to Cartord</h1>
        <p className="mt-2 text-sm text-ink/70">
          Don't have an account?{" "}
          <Link to="/signup" className="inline-flex items-center gap-1 whitespace-nowrap font-bold text-ink/70 hover:underline">
            Register now <Icon name="arrow" size={13} className="-rotate-45" />
          </Link>
        </p>
      </header>

      <div className="mt-7 space-y-4">
        <RoleTabs value={role} onChange={setRole} options={roles} />
        <InlineSuccess message={state.notice} />
        <form onSubmit={submit} className="space-y-4" noValidate>
          <Input label="Username" icon="user" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} error={errors.username} placeholder="Enter your username" />
          <Input label="Password" icon="lock" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} placeholder="Enter your password" />
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 text-sm">
            <label className="inline-flex cursor-pointer items-center gap-2 text-ink/75">
              <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} className="h-4 w-4 accent-brand-700" />
              Remember me
            </label>
            <Link to="/forgot-password" className="font-bold text-ink/70 hover:underline">Forgot password?</Link>
          </div>
          <InlineError message={apiError} />
          <Button type="submit" className="auth-submit w-full !rounded-lg" loading={busy}>Sign in</Button>
        </form>
        <div className="flex items-center gap-3 text-xs text-ink/45"><span className="h-px flex-1 bg-ink/10" /><span>or</span><span className="h-px flex-1 bg-ink/10" /></div>
        <Button type="button" variant="outline" className="signin-google w-full !rounded-lg" disabled={busy} onClick={continueWithGoogle}>
          <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18"><path fill="#4285F4" d="M21.6 12.2c0-.7-.1-1.4-.2-2.1H12v4h5.4a4.6 4.6 0 0 1-2 3v2.6h3.3c1.9-1.8 2.9-4.3 2.9-7.5Z"/><path fill="#34A853" d="M12 22c2.7 0 5-.9 6.7-2.4l-3.3-2.6c-.9.6-2 1-3.4 1-2.6 0-4.8-1.8-5.6-4.1H3v2.7A10 10 0 0 0 12 22Z"/><path fill="#FBBC05" d="M6.4 13.9a6 6 0 0 1 0-3.8V7.4H3a10 10 0 0 0 0 9.2l3.4-2.7Z"/><path fill="#EA4335" d="M12 6c1.5 0 2.8.5 3.8 1.5l2.9-2.9A9.6 9.6 0 0 0 12 2a10 10 0 0 0-9 5.4l3.4 2.7A6 6 0 0 1 12 6Z"/></svg> Continue with Google
        </Button>
      </div>
    </div>
  );
}
