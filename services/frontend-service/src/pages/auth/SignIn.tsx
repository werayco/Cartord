import { useState, type CSSProperties, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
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
          {o.label}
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

  const [role, setRole] = useState<LoginRole>("buyer");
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
    <div className="w-full max-w-[22rem]">
      <header className="text-center">
        <h1 className="whitespace-nowrap text-[clamp(1rem,5vw,1.75rem)] font-semibold tracking-tight">Welcome back to Cartord</h1>
        <p className="mt-2 text-sm text-ink/70">
          Don't have an account?{" "}
          <Link to="/signup" className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-ink hover:underline">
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
            <Link to="/forgot-password" className="font-semibold text-ink hover:underline">Forgot password?</Link>
          </div>
          <InlineError message={apiError} />
          <Button type="submit" className="auth-submit w-full !rounded-[5px]" loading={busy}>Sign in</Button>
        </form>
        <div className="flex items-center gap-3 text-xs text-ink/45"><span className="h-px flex-1 bg-ink/10" /><span>or</span><span className="h-px flex-1 bg-ink/10" /></div>
        <Button type="button" variant="secondary" className="w-full !rounded-[5px]" onClick={continueWithGoogle}>
          <span className="mr-2 text-base font-semibold">G</span> Continue with Google
        </Button>
      </div>
    </div>
  );
}
