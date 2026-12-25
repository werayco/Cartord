import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { preferencesApi, type PreferenceProfile } from "../api/preferences";
import { errorMessage } from "../api/http";

interface OnboardingState {
  profile: PreferenceProfile | null;
  update: (profile: PreferenceProfile) => void;
  reload: () => void;
  error: string | null;
}
const Context = createContext<OnboardingState | null>(null);
export const useOnboarding = () => {
  const value = useContext(Context);
  if (!value) throw new Error("OnboardingProvider is missing");
  return value;
};

export function OnboardingProvider({ children }: { children: ReactNode }) {
  const { status, role, user } = useAuth();
  const location = useLocation();
  const owner = status === "authed" && role === "buyer" ? user?.username ?? null : null;
  const [result, setResult] = useState<{ owner: string; profile: PreferenceProfile | null; error: string | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [dismissed, setDismissed] = useState<string | null>(null);
  useEffect(() => {
    setResult(null);
    setDismissed(null);
    if (!owner) return;
    const controller = new AbortController();
    preferencesApi.get(controller.signal).then(profile => {
      if (!controller.signal.aborted) setResult({ owner, profile, error: null });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ owner, profile: null, error: errorMessage(error) });
    });
    return () => controller.abort();
  }, [owner, attempt]);
  const current = result?.owner === owner ? result : null;
  const profile = current?.profile ?? null;
  const error = current?.error ?? null;
  const reload = () => { setResult(null); setAttempt(a => a + 1); };
  const update = (value: PreferenceProfile) => {
    if (owner) setResult({ owner, profile: value, error: null });
  };
  const needsOnboarding = profile && ["not_started", "in_progress"].includes(profile.onboarding_status);
  return <Context.Provider value={{ profile, update, reload, error }}>
    {owner && !current ? <div className="grid min-h-dvh place-items-center bg-surface text-ink" role="status">Getting your Cartord experience ready…</div>
      : error && dismissed !== owner && location.pathname !== "/onboarding" ? <div className="mx-auto grid min-h-[70vh] max-w-md content-center gap-4 px-6 text-ink"><h1 className="text-2xl font-semibold">Your profile is taking a moment</h1><p>{error}</p><button className="text-accent underline" onClick={reload}>Try again</button><button onClick={() => setDismissed(owner)}>Continue browsing for now</button></div>
      : needsOnboarding && location.pathname !== "/onboarding" ? <Navigate to="/onboarding" replace state={{ returnTo: location.pathname.startsWith("/signin") || location.pathname.startsWith("/auth/") ? "/shop" : location.pathname + location.search }} />
      : children}
  </Context.Provider>;
}
