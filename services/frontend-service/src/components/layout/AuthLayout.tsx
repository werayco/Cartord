import { useState } from "react";
import { SignInHero } from "./SignInHero";
import { ThemeToggle } from "../ui/ThemeToggle";
import { RouteContent } from "./RouteContent";
import { Link, Outlet, useMatch } from "react-router-dom";
import { Logo } from "../Logo";
import { Icon, type IconName } from "../ui/Icon";
import { useTheme } from "../../context/ThemeContext";

const highlights: { icon: IconName; text: string }[] = [
  { icon: "store", text: "Find products from independent sellers" },
  { icon: "chat", text: "Compare options with the Cartord assistant" },
  { icon: "package", text: "Manage listings and stock from your dashboard" },
];

export function AuthLayout() {
  const { darkMode } = useTheme();
  const [loginRole, setLoginRole] = useState<"buyer" | "seller">("buyer");
  const signIn = useMatch("/signin");
  const signUp = useMatch("/signup");
  const forgotPassword = useMatch("/forgot-password");
  const resetPassword = useMatch("/reset-password");
  const useSignInDesign = Boolean(signIn || signUp || forgotPassword || resetPassword);
  const showDashboardPreview = Boolean(signIn || signUp || forgotPassword || resetPassword);

  if (signIn || signUp || forgotPassword || resetPassword) {
    return (
      <div className={`auth-layout fluid-backdrop relative min-h-dvh bg-surface ${useSignInDesign ? "signin-revamp" : ""} ${showDashboardPreview ? "auth-account" : ""}`}>
        <header className="absolute inset-x-0 top-0 z-10 flex items-center justify-between px-5 py-5 sm:px-8 lg:px-10">
          {!showDashboardPreview && <Logo />}
          <div className="ml-auto flex items-center gap-3">
            {showDashboardPreview && (
              <Link to="/" className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-surface px-4 py-2 text-sm font-semibold text-ink transition-colors hover:bg-ink/5">
                <Icon name="home" size={16} /> Home
              </Link>
            )}
            <ThemeToggle />
          </div>
        </header>
        <main className="grid min-h-dvh md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          {useSignInDesign ? <SignInHero role={loginRole} /> : showDashboardPreview ? (
            <aside className={`auth-dashboard-panel relative isolate my-5 ml-5 hidden flex-col justify-center overflow-hidden rounded-2xl px-7 pb-8 pt-24 md:flex lg:my-6 lg:ml-6 lg:px-12 ${darkMode ? "bg-white text-fixed-ink" : "bg-fixed-ink text-white"}`}>
              <div aria-hidden="true" className={`pointer-events-none absolute -right-32 -top-32 -z-10 h-[32rem] w-[32rem] rounded-full border-[70px] ${darkMode ? "border-slate-100" : "border-white/5"}`} />
              <div aria-hidden="true" className={`pointer-events-none absolute -bottom-40 -left-32 -z-10 h-[32rem] w-[32rem] rotate-12 rounded-[5rem] border-[65px] ${darkMode ? "border-slate-100" : "border-white/5"}`} />
              <h2 className="max-w-sm text-3xl font-medium leading-tight tracking-tight lg:text-4xl">Your shopping, all in one place.</h2>
              <p className={`mt-4 max-w-sm text-sm leading-relaxed ${darkMode ? "text-slate-600" : "text-white/75"}`}>Manage your wallet, keep track of orders, and discover your next favorite.</p>
              <figure className="relative mt-8">
                <div className="grid" role="img" aria-label="Cartord buyer dashboard showing sample wallet balance, orders, and saved products">
                  <img src="/auth-dashboard-preview.png" width={1440} height={1080} alt="" aria-hidden="true" className={`auth-dashboard-image col-start-1 row-start-1 mx-auto max-h-[40dvh] w-auto max-w-full rounded-xl border border-white/20 shadow-2xl ${darkMode ? "opacity-0" : "opacity-100"}`} />
                  <img src="/auth-dashboard-preview-dark.png" width={1440} height={1080} alt="" aria-hidden="true" className={`auth-dashboard-image col-start-1 row-start-1 mx-auto max-h-[40dvh] w-auto max-w-full rounded-xl border border-slate-200 shadow-2xl ${darkMode ? "opacity-100" : "opacity-0"}`} />
                </div>
                <figcaption className={`mt-4 text-center text-xs ${darkMode ? "text-slate-500" : "text-white/65"}`}>A little preview of your dashboard Â· Sample data</figcaption>
              </figure>
            </aside>
          ) : (
          <aside aria-hidden="true" className="auth-preview relative isolate hidden items-center justify-center overflow-hidden md:flex">
            <img src="/auth-shopping-illustration.png" alt="" className="auth-preview-image h-full min-h-dvh w-full object-cover object-center" />
            <div className="relative w-full max-w-64 py-8">
              <div className="absolute inset-x-1 bottom-5 top-8 -rotate-6 rounded-3xl bg-brand-700/25" />
              <div className="relative rounded-3xl border border-ink/10 bg-surface p-4 shadow-xl">
                <div className="flex items-center gap-2.5 border-b border-ink/10 pb-3 text-sm font-semibold">
                  <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-50 text-accent"><Icon name="cart" size={16} /></span>
                  Shopping bag
                </div>
                <div className="flex items-center gap-3 py-4">
                  <div className="grid h-14 w-14 shrink-0 place-items-center rounded-xl bg-brand-100 text-accent"><Icon name="package" size={23} /></div>
                  <div>
                    <p className="text-sm font-semibold">Canvas tote</p>
                    <p className="mt-0.5 text-xs text-ink/65">Natural cotton</p>
                  </div>
                </div>
                <div className="flex justify-between border-t border-dashed border-ink/15 pt-3 text-sm">
                  <span className="text-ink/65">Subtotal</span><span className="font-semibold">â‚¦8,500</span>
                </div>
              </div>
              <div className="absolute -right-4 top-2 flex rotate-6 items-center gap-2 rounded-full border border-brand-100 bg-surface px-3 py-2 text-xs font-semibold text-accent shadow-card">
                <Icon name="check" size={15} /> Added to cart
              </div>
            </div>
          </aside>
          )}
          <RouteContent className="grid min-w-0 place-items-center px-6 pb-10 pt-24 sm:px-12 lg:pb-14">
            <Outlet context={{ loginRole, setLoginRole }} />
          </RouteContent>
        </main>
      </div>
    );
  }

  return (
    <div className="auth-layout fluid-backdrop flex min-h-screen flex-col bg-surface">
      <header className="mx-auto flex w-full items-center justify-between max-w-7xl px-4 py-5 sm:px-6 lg:px-10">
        <Logo />
        <ThemeToggle />
      </header>
      <main className="mx-auto grid w-full max-w-7xl flex-1 items-center gap-10 px-4 pb-12 pt-4 sm:px-6 lg:grid-cols-2 lg:gap-16 lg:px-10 lg:py-10">
        <aside className="landing-preview hidden rounded-[2rem] border border-brand-100 p-10 lg:block xl:p-14">
          <h2 className="text-balance text-5xl font-medium leading-[1.1] tracking-[-0.05em]">
            Shop smarter.
            <span className="block font-extrabold text-accent">Sell better.</span>
          </h2>
          <ul className="mt-8 space-y-2.5">
            {highlights.map(({ icon, text }) => (
              <li key={icon} className="flex items-center gap-3 rounded-full border border-white bg-surface/80 p-1.5 pr-4 text-sm font-semibold">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand-100 text-accent">
                  <Icon name={icon} size={17} />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </aside>
        <RouteContent className="mx-auto w-full max-w-md">
          <Outlet context={{ loginRole, setLoginRole }} />
        </RouteContent>
        </main>
    </div>
  );
}
