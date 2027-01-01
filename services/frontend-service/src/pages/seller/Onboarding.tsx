import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { sellerPreferencesApi, type PreferenceProfile } from "../../api/preferences";
import { errorMessage } from "../../api/http";
import { useOnboarding } from "../../context/OnboardingContext";
import { Logo } from "../../components/Logo";
import { ThemeToggle } from "../../components/ui/ThemeToggle";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { InlineError } from "../../components/ui/feedback";

const stages = ["About you", "Location & currency", "Stay in touch"];

export default function SellerOnboarding() {
  const { profile, update, error: loadError, reload } = useOnboarding();
  const [draft, setDraft] = useState<PreferenceProfile | null>(null);
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lock = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const navigate = useNavigate();
  const location = useLocation();
  const returnTo = (location.state as { returnTo?: string } | null)?.returnTo;
  const destination = returnTo?.startsWith("/seller/") && !returnTo.startsWith("/seller/onboarding") ? returnTo : "/seller";
  useEffect(() => {
    if (profile && !draft) {
      setDraft(profile);
      setStep(profile.onboarding_status === "completed" ? 0 : Math.min(profile.current_step, 2));
    }
  }, [profile, draft]);
  useEffect(() => { heading.current?.focus(); }, [step]);
  const save = async (next: number, status: "in_progress" | "skipped" | "completed") => {
    if (!draft || lock.current) return;
    lock.current = true;
    setBusy(true);
    setError(null);
    try {
      const saved = await sellerPreferencesApi.save({
        preferred_name: draft.preferred_name.trim(), country: draft.country.trim(), currency: draft.currency || "NGN",
        preferences: draft.preferences, current_step: next, onboarding_status: status, expected_revision: draft.revision,
      });
      setDraft(saved);
      update(saved);
      if (status !== "in_progress") navigate(destination, { replace: true });
      else setStep(next);
    } catch (err) { setError(errorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  };
  if (!draft) return <main className="mx-auto grid min-h-[70vh] max-w-md content-center gap-4 px-6"><p role="status">{loadError || "Loading your seller preferences..."}</p>{loadError && <Button onClick={reload}>Try again</Button>}</main>;
  return <div className="onboarding-page min-h-dvh bg-cream text-ink">
    <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8"><Logo /><ThemeToggle /></header>
    <main className="mx-auto grid max-w-6xl gap-8 px-5 pb-12 pt-6 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:gap-14 lg:pt-12">
      <aside>
        <span className="inline-flex items-center gap-2 rounded-full border border-ink/10 bg-surface px-3 py-1.5 text-xs font-semibold"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Made for your business</span>
        <h1 className="mt-5 text-4xl font-semibold leading-tight tracking-tight">Your business.<br /><span className="text-emerald-500">Your Cartord.</span></h1>
        <p className="mt-4 max-w-sm text-sm leading-relaxed text-ink/65">A few details make your seller workspace feel more personal. Every question is optional, and you can change your answers from Profile anytime.</p>
        <p className="mt-7 text-xs text-ink/60">Step {step + 1} of {stages.length}</p>
        <div role="progressbar" aria-label="Seller onboarding" aria-valuemin={0} aria-valuemax={3} aria-valuenow={step + 1} className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink/10"><div className="h-full rounded-full bg-emerald-500" style={{ width: `${(step + 1) / 3 * 100}%` }} /></div>
        <ol className="mt-6 hidden space-y-4 lg:block">{stages.map((title, index) => <li key={title} aria-current={index === step ? "step" : undefined} className={`text-sm ${index === step ? "font-semibold" : "text-ink/55"}`}>{index + 1}. {title}</li>)}</ol>
      </aside>
      <form className="min-w-0 rounded-3xl border border-ink/10 bg-surface p-5 shadow-card sm:p-8" onSubmit={event => { event.preventDefault(); void save(Math.min(step + 1, 2), step === 2 ? "completed" : "in_progress"); }}>
        <fieldset disabled={busy} className="min-w-0 space-y-6 disabled:opacity-70">
          <h2 ref={heading} tabIndex={-1} className="text-2xl font-semibold tracking-tight outline-none">{stages[step]}</h2>
          {step === 0 && <><p className="text-sm text-ink/65">How would you like us to greet you in your seller workspace?</p><Input label="What should we call you?" autoComplete="given-name" maxLength={80} placeholder="Your preferred name" value={draft.preferred_name} onChange={e => setDraft({ ...draft, preferred_name: e.target.value })} /><p className="text-xs text-ink/55">This changes your greeting, not your account name.</p></>}
          {step === 1 && <><Input label="Country or region" autoComplete="country-name" maxLength={80} placeholder="e.g. Nigeria" value={draft.country} onChange={e => setDraft({ ...draft, country: e.target.value })} /><Input label="City or area (optional)" autoComplete="address-level2" maxLength={80} placeholder="e.g. Lagos" value={draft.preferences.city || ""} onChange={e => setDraft({ ...draft, preferences: { ...draft.preferences, city: e.target.value } })} /><label className="block text-sm font-semibold">Preferred currency<select className="field mt-2" value={draft.currency || "NGN"} onChange={e => setDraft({ ...draft, currency: e.target.value })}><option value="NGN">NGN (Nigerian naira)</option><option value="USD">USD (US dollar)</option></select></label><p className="text-xs leading-relaxed text-ink/55">USD is for display only when an exchange rate is available. Product prices and settlement remain in NGN. This location does not change your business or shipping address.</p></>}
          {step === 2 && <><p className="text-sm text-ink/65">Choose what you want in your inbox. Both are optional and off unless you opt in.</p>{([
            ["email_updates", "Seller tips & product updates", "Receive optional emails about selling tools, improvements, and tips."],
            ["newsletter", "Cartord newsletter", "Receive marketplace news, stories, and inspiration."],
          ] as const).map(([key, title, note]) => <label key={key} className="flex cursor-pointer items-start gap-3 rounded-2xl border border-ink/10 p-4"><input type="checkbox" className="mt-1 h-4 w-4 shrink-0 accent-emerald-500" checked={draft.preferences[key] ?? false} onChange={e => setDraft({ ...draft, preferences: { ...draft.preferences, [key]: e.target.checked } })} /><span><span className="block text-sm font-semibold">{title}</span><span className="mt-1 block text-xs leading-relaxed text-ink/60">{note}</span></span></label>)}<p className="text-xs leading-relaxed text-ink/55">Essential account, security, and transaction emails are separate from these preferences.</p></>}
          <InlineError message={error} />
          <div className="flex items-center justify-between gap-3 border-t border-ink/10 pt-6">{step > 0 ? <Button type="button" variant="ghost" onClick={() => void save(step - 1, "in_progress")}>Back</Button> : <span />}<Button type="submit" loading={busy}>{step === 2 ? "Save preferences" : "Continue"}</Button></div>
          <button type="button" className="text-xs font-semibold text-ink/60 underline underline-offset-4" onClick={() => void save(step, "skipped")}>Save & finish later</button>
        </fieldset>
      </form>
    </main>
  </div>;
}
