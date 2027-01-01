import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { preferencesApi, type PreferenceProfile, type ShoppingPreferences } from "../../api/preferences";
import { authApi } from "../../api/auth";
import { errorMessage } from "../../api/http";
import { useOnboarding } from "../../context/OnboardingContext";
import { useAuth } from "../../context/AuthContext";
import { Logo } from "../../components/Logo";
import { ThemeToggle } from "../../components/ui/ThemeToggle";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { Icon } from "../../components/ui/Icon";

const stages = ["Welcome", "About you", "Your interests", "How you shop", "Recommendations"];
const categories = [["electronics", "Electronics"], ["fashion", "Fashion & accessories"], ["home", "Home & living"], ["beauty", "Beauty & personal care"], ["groceries", "Groceries"], ["sports", "Sports & outdoors"], ["books", "Books & stationery"], ["toys", "Toys & games"], ["automotive", "Automotive"], ["health", "Health & wellness"]];
const priorities = [["price", "A great price"], ["quality", "Quality"], ["brand", "Brands I trust"], ["reviews", "Customer reviews"], ["durability", "Built to last"], ["sustainability", "Sustainability"]];
const recommendations = [["interests", "More of what I love"], ["budget", "Finds within my budget"], ["trending", "Trending products"], ["highly_rated", "Highly rated picks"], ["new_arrivals", "New arrivals"], ["favorite_brands", "My favorite brands"]];
const styles = [["budget", "Budget-friendly", "Keep the price low"], ["value", "Value for money", "Balance price and quality"], ["premium", "Premium", "Invest in something special"], ["no_preference", "Keep my options open", "It depends on the product"]] as const;

function Choices({ label, options, selected, onChange }: { label: string; options: string[][]; selected: string[]; onChange: (values: string[]) => void }) {
  return <fieldset><legend className="mb-3 font-semibold">{label} <span className="text-sm font-normal text-ink/55">· Choose any</span></legend><div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
    {options.map(([id, title]) => <button type="button" key={id} aria-pressed={selected.includes(id)} onClick={() => onChange(selected.includes(id) ? selected.filter(v => v !== id) : [...selected, id])} className={`flex min-h-14 items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-left text-sm transition-colors ${selected.includes(id) ? "border-accent bg-brand-50 text-accent" : "border-ink/10 bg-surface text-ink hover:border-ink/30"}`}><span>{title}</span><span aria-hidden="true" className={`grid h-5 w-5 shrink-0 place-items-center rounded-full border ${selected.includes(id) ? "border-accent bg-accent text-white" : "border-ink/25"}`}>{selected.includes(id) && <Icon name="check" size={12} />}</span></button>)}
  </div></fieldset>;
}

function StepTitle({ title, children }: { title: string; children: ReactNode }) {
  return <div className="mb-7"><h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2><p className="mt-3 text-sm leading-relaxed text-ink/65">{children}</p></div>;
}

export default function Onboarding() {
  const { profile, update, error: loadError, reload } = useOnboarding();
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [draft, setDraft] = useState<PreferenceProfile | null>(null);
  const [step, setStep] = useState(0);
  const [products, setProducts] = useState("");
  const [brands, setBrands] = useState("");
  const [groqKey, setGroqKey] = useState("");
  const [keyConfigured, setKeyConfigured] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const lock = useRef(false);
  const stage = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);
  useEffect(() => {
    let active = true;
    authApi.groqApiKeyStatus().then(status => {
      if (active) setKeyConfigured(status.configured);
    }).catch(() => undefined);
    return () => { active = false; };
  }, []);
  useEffect(() => {
    if (profile && !initialized.current) {
      initialized.current = true;
      setDraft(profile);
      setStep(profile.onboarding_status === "completed" ? 1 : profile.current_step);
      setProducts(profile.preferences.frequent_products.join(", "));
      setBrands(profile.preferences.favorite_brands.join(", "));
    }
  }, [profile]);
  useEffect(() => { stage.current?.focus(); }, [step, done]);
  const returnTo = (location.state as { returnTo?: string } | null)?.returnTo;
  const destination = returnTo && /^\/(?!\/)/.test(returnTo) && !/^\/(onboarding|signin|signup|auth)(\/|\?|$)/.test(returnTo) ? returnTo : "/shop";
  const field = (key: "preferred_name" | "country" | "currency", value: string) => setDraft(d => d && ({ ...d, [key]: value }));
  const preference = <K extends keyof ShoppingPreferences>(key: K, value: ShoppingPreferences[K]) => setDraft(d => d && ({ ...d, preferences: { ...d.preferences, [key]: value } }));
  const split = (value: string) => [...new Set(value.split(",").map(v => v.trim()).filter(Boolean))];

  const save = async (next: number, status: "in_progress" | "skipped" | "completed") => {
    if (!draft || lock.current) return;
    lock.current = true;
    setBusy(true); setError(null);
    try {
      if (groqKey.trim()) {
        try {
          await authApi.saveGroqApiKey(groqKey.trim());
          setGroqKey("");
          setKeyConfigured(true);
        } catch {
          setError("Couldn't save your Groq API key. Please try again, or clear the field to continue without it.");
          return;
        }
      }
      const saved = await preferencesApi.save({
        preferred_name: draft.preferred_name.trim(), country: draft.country.trim(), currency: draft.currency.trim().toUpperCase(),
        preferences: { ...draft.preferences, frequent_products: split(products), favorite_brands: split(brands) },
        current_step: next, onboarding_status: status, expected_revision: draft.revision,
      });
      setDraft(saved); update(saved);
      if (status === "skipped") navigate(destination, { replace: true });
      else if (status === "completed") setDone(true);
      else setStep(next);
    } catch (err) { setError(errorMessage(err)); }
    finally { lock.current = false; setBusy(false); }
  };

  if (!draft) return <div className="onboarding-page mx-auto grid min-h-[70vh] max-w-md content-center gap-4 px-6 text-ink"><p role="status">{loadError || "Loading your preferences…"}</p>{loadError && <Button onClick={reload}>Try again</Button>}</div>;
  const p = draft.preferences;
  return <div className="onboarding-page min-h-dvh bg-cream text-ink">
    <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8"><Logo /><ThemeToggle /></header>
    <main className="mx-auto grid max-w-6xl gap-8 px-5 pb-12 pt-4 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:gap-14 lg:pt-10">
      <aside className="lg:sticky lg:top-8 lg:self-start">
        <span className="inline-flex items-center gap-2 rounded-full border border-ink/10 bg-surface px-3 py-1.5 text-xs font-semibold"><span className="h-2 w-2 rounded-full bg-emerald-500" /> A little more you</span>
        <h1 className="mt-5 text-3xl font-semibold leading-tight tracking-tight sm:text-4xl lg:text-5xl">Your world.<br /><span className="text-accent">Your kind of finds.</span></h1>
        <p className="mt-4 max-w-sm text-sm leading-relaxed text-ink/65">A few small details help Cartord understand what you love. You choose what to share, and you can change it anytime.</p>
        <div className="mt-7" aria-label="Onboarding progress"><div className="mb-2 flex justify-between text-xs text-ink/65"><span>{done ? "Profile complete" : stages[step]}</span><span>{done ? "5 of 5" : `${step + 1} of 5`}</span></div><div role="progressbar" aria-label="Onboarding" aria-valuemin={0} aria-valuemax={5} aria-valuenow={done ? 5 : step + 1} className="h-1.5 overflow-hidden rounded-full bg-ink/10"><div className="h-full rounded-full bg-accent transition-[width] duration-300 motion-reduce:transition-none" style={{ width: `${(done ? 5 : step + 1) * 20}%` }} /></div></div>
        <ol className="mt-7 hidden space-y-4 lg:block">{stages.map((label, i) => <li key={label} aria-current={!done && i === step ? "step" : undefined} className={`flex items-center gap-3 text-sm ${i === step && !done ? "font-semibold text-ink" : "text-ink/55"}`}><span className={`grid h-8 w-8 place-items-center rounded-full border ${i <= step || done ? "border-accent bg-brand-50 text-accent" : "border-ink/10"}`}>{i < step || done ? <Icon name="check" size={14} /> : i + 1}</span>{label}</li>)}</ol>
      </aside>
      <section className="rounded-3xl border border-ink/10 bg-surface p-5 shadow-card sm:p-8">
        <div ref={stage} tabIndex={-1} className="outline-none" aria-label={done ? "Profile complete" : stages[step]}>
        {done ? <div className="onboarding-step py-12 text-center"><span className="mx-auto grid h-16 w-16 place-items-center rounded-full bg-brand-50 text-accent"><Icon name="check" size={30} /></span><h2 className="mt-6 text-3xl font-semibold">You're all set{draft.preferred_name ? `, ${draft.preferred_name}` : ""}!</h2><p className="mx-auto mt-4 max-w-sm text-sm leading-relaxed text-ink/65">Thanks for sharing a little about yourself. Your preferences are saved for future personalized recommendations. You can update them in Settings anytime.</p><Button className="mt-8" onClick={() => navigate(destination, { replace: true })}>{destination === "/buyer/profile" ? "Back to settings" : "Explore Cartord"} <Icon name="arrow" size={16} /></Button></div>
        : <form onSubmit={event => { event.preventDefault(); void save(Math.min(4, step + 1), step === 4 ? "completed" : "in_progress"); }}>
          <fieldset disabled={busy} className="min-w-0 disabled:opacity-70">
          <div key={step} className="onboarding-step">
            {step === 0 && <><StepTitle title={`Welcome${user?.name ? `, ${user.name.split(" ")[0]}` : ""}!`}>Let's make Cartord feel a little more personal. Tell us what you enjoy, and help shape the recommendations you'll see in the future.</StepTitle><div className="mb-7 rounded-2xl bg-brand-50 p-5 text-sm leading-relaxed text-ink/75">About two minutes. No wrong answers.<br />Every question is optional.</div><Input label="What should we call you?" autoComplete="given-name" maxLength={80} placeholder="Your preferred name" value={draft.preferred_name} onChange={e => field("preferred_name", e.target.value)} /></>}
            {step === 1 && <><StepTitle title="A little about you">Help us put your shopping in context. These preferences won't change your delivery address or checkout currency.</StepTitle><div className="space-y-5"><Input label="Preferred name" maxLength={80} autoComplete="given-name" value={draft.preferred_name} onChange={e => field("preferred_name", e.target.value)} /><Input label="Country or region you shop from" maxLength={80} autoComplete="country-name" placeholder="e.g. Nigeria" value={draft.country} onChange={e => field("country", e.target.value)} /><div><label className="block text-sm font-semibold">Preferred currency<select className="field mt-2" aria-describedby="currency-hint" value={draft.currency === "USD" ? "USD" : "NGN"} onChange={e => field("currency", e.target.value)}><option value="NGN">NGN (Nigerian naira)</option><option value="USD">USD (US dollar)</option></select></label><p id="currency-hint" className="mt-2 text-xs text-ink/55">USD is for display only. Payments are charged in NGN. More currencies will be added later.</p></div></div></>}
            {step === 1 && <div className="mt-6 space-y-3 border-t border-ink/10 pt-6">
              <Input label="Groq API key" type="password" autoComplete="new-password" spellCheck={false} value={groqKey} onChange={e => setGroqKey(e.target.value)} aria-describedby="groq-key-description" placeholder={keyConfigured ? "Key saved - enter a new key to replace it" : "Enter your Groq API key (optional)"} />
              <p id="groq-key-description" className="text-sm leading-relaxed text-ink/60">Your API key will be used for chatbot inference to generate AI responses. It is encrypted before storage and never shown again. Get your key from <a className="font-semibold text-accent underline underline-offset-4" href="https://console.groq.com/keys" target="_blank" rel="noopener noreferrer">Groq Console</a>. You can add or replace it later in Settings.</p>
              {keyConfigured && <p role="status" className="text-sm text-ink/60">A Groq API key is saved securely.</p>}
            </div>}
            {step === 2 && <><StepTitle title="What catches your eye?">Pick your favorite categories, or leave room for a little of everything.</StepTitle><Choices label="I'm interested in" options={categories} selected={p.categories} onChange={v => preference("categories", v)} /><div className="mt-6 space-y-5"><Input label="Products you often shop for" maxLength={1000} placeholder="Headphones, trainers, coffee…" hint="Separate items with commas (up to 20)." value={products} onChange={e => setProducts(e.target.value)} /><Input label="Brands you love" maxLength={1000} placeholder="Add any favorites" hint="Separate brands with commas (up to 20)." value={brands} onChange={e => setBrands(e.target.value)} /></div></>}
            {step === 3 && <><StepTitle title="What makes it worth it?">Everyone shops differently. Tell us what matters to you.</StepTitle><Choices label="My priorities" options={priorities} selected={p.priorities} onChange={v => preference("priorities", v)} /><fieldset className="mt-6"><legend className="mb-3 font-semibold">My shopping style</legend><div className="grid gap-2 sm:grid-cols-2">{styles.map(([id, title, note]) => <label key={id} className={`cursor-pointer rounded-2xl border p-4 ${p.shopping_style === id ? "border-accent bg-brand-50" : "border-ink/10"}`}><input className="mr-2 accent-blue-600" type="radio" name="shopping-style" value={id} checked={p.shopping_style === id} onChange={() => preference("shopping_style", id)} /><span className="text-sm font-semibold">{title}</span><span className="mt-2 block text-xs text-ink/60">{note}</span></label>)}</div></fieldset><div className="mt-6"><p className="mb-3 text-sm font-semibold">Typical budget per product {`(${draft.currency || "NGN"})`} · Optional</p><div className="grid grid-cols-2 gap-3"><Input label="Minimum" type="number" min={0} max={1e12} step="any" value={p.budget_min ?? ""} onChange={e => preference("budget_min", e.target.value === "" ? null : e.target.value)} /><Input label="Maximum" type="number" min={0} max={1e12} step="any" value={p.budget_max ?? ""} onChange={e => preference("budget_max", e.target.value === "" ? null : e.target.value)} /></div><p className="mt-2 text-xs text-ink/55">Budgets use your preferred currency; an empty preference means NGN.</p></div><label className="mt-6 block text-sm font-semibold">Open to new and trending products?<select className="field mt-2" value={p.discover_trending === null ? "" : String(p.discover_trending)} onChange={e => preference("discover_trending", e.target.value === "" ? null : e.target.value === "true")}><option value="">No preference</option><option value="true">Yes, surprise me</option><option value="false">I prefer familiar favorites</option></select></label></>}
            {step === 4 && <><StepTitle title="Your next great find">What would you like us to keep an eye out for? Choose the kinds of recommendations that interest you.</StepTitle><Choices label="I'd like to discover" options={recommendations} selected={p.recommendations} onChange={v => preference("recommendations", v)} /><div className="mt-7 rounded-2xl bg-brand-50 p-5 text-sm leading-relaxed text-ink/70">Your choices are saved to your account. Shopping activity is separate from these preferences, and you can change your answers in Settings.</div></>}
          </div>
          {error && <p className="mt-5 text-sm text-red-600" role="alert">{error}</p>}
          <div className="mt-8 flex items-center justify-between gap-3 border-t border-ink/10 pt-6">{step > 0 ? <Button variant="ghost" type="button" onClick={() => void save(step - 1, "in_progress")}>Back</Button> : <span />}<Button type="submit" loading={busy}>{step === 0 ? "Let's begin" : step === 4 ? "Save my preferences" : "Continue"}<Icon name="arrow" size={15} /></Button></div>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-xs text-ink/55"><span>Progress saves with Back or Continue.</span><button type="button" className="font-semibold text-ink/70 underline underline-offset-4" onClick={() => void save(step, "skipped")}>Save & finish later</button></div>
          </fieldset>
        </form>}
        </div>
      </section>
    </main>
  </div>;
}
