import { RouteContent } from "./RouteContent";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Logo } from "../Logo";
import { Icon, type IconName } from "../ui/Icon";
import { LinkButton } from "../ui/Button";
import { useAuth } from "../../context/AuthContext";
import { useShop } from "../../context/ShopContext";
import { ThemeToggle } from "../ui/ThemeToggle";
import { AssistantShortcut } from "./AssistantShortcut";

const buyerMenu = [
  { to: "/buyer", label: "Dashboard", icon: "layout", end: true },
  { to: "/buyer/profile", label: "Settings", icon: "settings" },
] satisfies Array<{ to: string; label: string; icon: IconName; end?: boolean }>;

function beginRouteTransition() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.documentElement.classList.add("route-leaving");
  window.setTimeout(() => document.documentElement.classList.remove("route-leaving"), 260);
}

function Navbar() {
  const { status, role, logout } = useAuth();
  const { cartCount } = useShop();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const isHome = pathname === "/";
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > (document.querySelector(".home-atmosphere")?.getBoundingClientRect().height ?? 300));
    update(); window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [pathname]);
  const themed = isHome || pathname === "/about" || pathname === "/shop" || pathname.startsWith("/product/");
  const isBuyer = status === "authed" && role === "buyer";
  const accountMenu = role === "seller"
    ? [{ to: "/seller", label: "Dashboard", icon: "layout", end: true }, { to: "/seller/profile", label: "Settings", icon: "settings" }]
    : buyerMenu;

  const link = ({ isActive }: { isActive: boolean }) =>
    `nav-swash-link rounded-full px-3 py-1.5 text-sm font-semibold transition-colors ${isActive ? (themed ? "landing-surface shadow-sm" : "bg-white/15") : (themed ? "landing-hover" : "hover:bg-white/10")}`;

  return (
    <header className={`z-40 ${isHome ? `home-navbar sticky top-0 ${scrolled ? "is-scrolled" : ""}` : themed ? "landing-header sticky top-0 backdrop-blur" : "public-nav-solid sticky top-0 bg-brand-800 text-white"}`}>
      <div className="mx-auto flex max-w-7xl items-center gap-2 px-3 py-3.5 sm:gap-3 sm:px-6">
        <Logo dark={!themed} />
        <nav className={`hidden items-center gap-1 ${isHome || themed ? "lg:flex absolute left-1/2 -translate-x-1/2" : "ml-4 lg:flex"}`} aria-label="Main">
          {themed && <NavLink to="/" end className={link}>Home</NavLink>}
          <NavLink to="/shop" className={link}>Shop</NavLink>
          <NavLink to="/about" className={link}>About</NavLink>
          {status !== "authed" && <NavLink to="/chat" className={link}>AI assistant</NavLink>}
        </nav>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {role === "buyer" && (
            <Link to="/buyer/cart" className={`relative rounded-full p-2 ${themed ? "landing-hover" : "hover:bg-white/10"}`} aria-label={`Cart, ${cartCount} items`}>
              <Icon name="cart" size={20} />
              {cartCount > 0 && (
                <span className={`absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[11px] font-bold ${themed ? "landing-yellow" : "bg-lime-400 text-fixed-ink"}`}>
                  {cartCount}
                </span>
              )}
            </Link>
          )}
          {status === "authed" ? null : themed ? (
            <>
              {!isHome && pathname !== "/about" && <Link to="/signup" className="rounded-full landing-yellow px-3 py-2 text-sm font-semibold transition-colors sm:px-4">Sign up</Link>}
              <Link onClick={beginRouteTransition} to="/signin" className={isHome ? "landing-secondary order-1 inline-flex items-center gap-1.5 rounded-lg border landing-border px-2.5 py-2 text-xs font-semibold sm:px-4 sm:text-sm lg:order-none" : "landing-secondary hidden rounded-full px-5 py-2 text-sm font-semibold transition-colors sm:inline-flex"}>Sign in {isHome && <Icon name="arrow" size={13} className="-rotate-45" />}</Link>
            </>
          ) : (
            <>
              <Link onClick={beginRouteTransition} to="/signin" className="hidden px-3 text-sm font-semibold hover:underline sm:inline">Sign in</Link>
              <LinkButton to="/signin" size="sm">Get started</LinkButton>
            </>
          )}
          <ThemeToggle />
          <button
            className={`rounded-full p-2 ${themed ? "landing-hover" : "hover:bg-white/10"} ${status === "authed" ? "" : isHome ? "hidden" : "lg:hidden"}`}
            onClick={() => setOpen((o) => !o)}
            aria-label="Account menu"
            aria-expanded={open}
          >
            <Icon name={open ? "x" : "menu"} size={20} />
          </button>
        </div>
      </div>
      {open && status === "authed" && (
        <div className={`motion-enter absolute right-4 top-full z-50 w-72 max-w-[calc(100vw-2rem)] rounded-2xl border p-3 shadow-xl sm:right-6 ${themed ? "landing-border landing-surface" : "border-ink/10 bg-surface text-ink"}`}>
          <nav className="space-y-1" aria-label="Buyer menu">
            {accountMenu.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold ${
                    isActive ? (themed ? "landing-surface shadow-sm" : "bg-brand-50 text-accent") : (themed ? "landing-hover" : "hover:bg-ink/5")
                  }`
                }
              >
                <Icon name={item.icon} size={18} />
                {item.label}
              </NavLink>
            ))}
          </nav>
          <button
            onClick={() => {
              setOpen(false);
              logout();
            }}
            className={`mt-2 flex w-full items-center gap-3 border-t px-3 pt-3 text-left text-sm font-semibold ${themed ? "landing-border landing-muted" : "border-ink/10 text-ink/70 hover:text-ink"}`}
          >
            <Icon name="logout" size={18} />
            Log out
          </button>
        </div>
      )}
      {open && status !== "authed" && (
        <div className={`motion-enter space-y-3 border-t px-4 py-4 ${themed ? "landing-border" : "border-white/10"} ${isHome ? "xl:hidden" : "lg:hidden"}`}>
          <div className="flex flex-col gap-1">
            {themed && <NavLink to="/" end className={link} onClick={() => setOpen(false)}>Home</NavLink>}
            <NavLink to="/shop" className={link} onClick={() => setOpen(false)}>Shop</NavLink>
            <NavLink to="/about" className={link} onClick={() => setOpen(false)}>About</NavLink>
            <NavLink to="/signup?role=seller" className={link} onClick={() => setOpen(false)}>Sell</NavLink>
            {status !== "authed" && <NavLink to="/chat" className={link} onClick={() => setOpen(false)}>AI assistant</NavLink>}
            {themed && <a href="/#faq" className="rounded-full px-3 py-1.5 text-sm font-semibold landing-hover" onClick={() => setOpen(false)}>FAQ</a>}
            {themed && status !== "authed" && <NavLink to="/signin" className={link} onClick={() => setOpen(false)}>Sign in</NavLink>}
          </div>
        </div>
      )}
    </header>
  );
}

const landingFooterGroups = [
  { title: "Marketplace", links: [{ label: "Browse products", to: "/shop" }, { label: "Ask the assistant", to: "/chat" }] },
  { title: "Account", links: [{ label: "Sign in", to: "/signin" }, { label: "Create an account", to: "/signup" }] },
  { title: "Sell", links: [{ label: "Start selling", to: "/signup?role=seller" }, { label: "Seller dashboard", to: "/seller" }] },
  { title: "Help", links: [{ label: "About Cartord", to: "/about" }, { label: "Shopping FAQ", to: "#faq" }, { label: "Reset your password", to: "/forgot-password" }] },
];

function LandingFooter() {
  const linkClass = "transition-colors hover:text-white hover:underline";

  return (
    <footer className="mx-auto mb-6 w-full max-w-7xl px-4 sm:px-8 lg:px-10">
      <section className="mx-auto max-w-3xl px-4 py-16 text-center sm:py-20">
        <div className="mb-4 flex justify-center gap-1 text-amber-500" role="img" aria-label="5 out of 5 stars">{Array.from({ length: 5 }, (_, index) => <Icon key={index} name="star" size={20} fill="currentColor" />)}</div>
        <blockquote className="text-2xl font-medium leading-tight tracking-tight text-ink sm:text-3xl">&ldquo;Cartord makes it simple to discover great products and grow an independent store.&rdquo;</blockquote>
        <p className="mt-6 text-sm font-semibold text-ink">Olanrewaju Eniola</p>
        <p className="mt-1 text-xs text-ink/55">Cartord customer</p>
      </section>
      <div className="landing-footer-panel rounded-2xl px-5 py-7 text-white/70 sm:px-8 lg:px-10 lg:py-9">
        <div className="mb-9 flex flex-wrap items-center justify-between gap-4 rounded-xl bg-white/5 p-5">
          <div><h2 className="text-lg font-semibold text-white">Start shopping smarter today</h2><p className="mt-1 text-sm text-white/60">Explore independent sellers and find your next favorite.</p></div>
          <Link to="/signin" className="rounded-[5px] bg-white px-4 py-2 text-sm font-semibold text-ink hover:bg-slate-200">Get started</Link>
        </div>
        <nav aria-label="Footer" className="grid grid-cols-2 items-start gap-x-4 gap-y-6 md:grid-cols-[1fr_1fr_1.45fr_1fr_1fr] md:gap-5">
          <div className="col-span-2 flex justify-center pb-1 md:col-span-1 md:col-start-3 md:row-start-1 md:self-center md:pb-0">
            <Logo dark />
          </div>
          {landingFooterGroups.map(({ title, links }, index) => (
            <div key={title} className={index < 2 ? "md:row-start-1" : "md:row-start-1 md:justify-self-end"}>
              <h2 className="mb-2 text-xs font-semibold text-white sm:text-sm">{title}</h2>
              <ul className="space-y-1.5 text-xs">
                {links.map(({ label, to }) => (
                  <li key={to}>
                    {to.startsWith("#") ? <a href={to} className={linkClass}>{label}</a> : <Link to={to} className={linkClass}>{label}</Link>}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="mt-7 flex flex-wrap items-center justify-between gap-3 border-t border-white/25 pt-3 text-xs sm:mt-9">
          <p>Â© {new Date().getFullYear()} Cartord. All rights reserved.</p>
          <a href="#" className={linkClass}>Back to top</a>
        </div>
      </div>
    </footer>
  );
}

function Footer() {
  const { pathname } = useLocation();
  const isHome = pathname === "/";
  const themed = isHome || pathname === "/shop" || pathname.startsWith("/product/");
  const heading = `mb-3 text-sm font-bold ${themed ? "landing-text" : "text-white"}`;
  const link = themed ? "hover:underline" : "hover:text-white";
  return (
    <footer className={themed ? "mx-4 mb-6 mt-6 rounded-[2rem] border landing-border landing-soft p-2 landing-muted sm:mx-auto sm:w-[calc(100%-3rem)] sm:max-w-5xl" : "mt-16 bg-fixed-ink text-white/70"}>
      <div className={`mx-auto grid max-w-7xl gap-8 px-4 sm:px-6 md:grid-cols-4 ${themed ? "rounded-[1.5rem] border landing-border landing-surface py-8" : "py-12"}`}>
        <div className="md:col-span-2">
          <Logo dark={!themed} />
          <p className="mt-3 max-w-sm text-sm">An AI-powered marketplace where independent sellers and curious shoppers meet.</p>
        </div>
        <div>
          <h3 className={heading}>Marketplace</h3>
          <ul className="space-y-2 text-sm">
            <li><Link className={link} to="/about">About Cartord</Link></li>
            <li><Link className={link} to="/shop">Browse products</Link></li>
            <li><Link className={link} to="/chat">Ask the AI assistant</Link></li>
            <li><Link className={link} to="/signup?role=seller">Become a seller</Link></li>
          </ul>
        </div>
        <div>
          <h3 className={heading}>Account</h3>
          <ul className="space-y-2 text-sm">
            <li><Link className={link} to="/signin">Sign in</Link></li>
            <li><Link className={link} to="/signup">Create account</Link></li>
            <li><Link className={link} to="/forgot-password">Forgot password</Link></li>
          </ul>
        </div>
      </div>
      <div className={`py-4 text-center text-xs ${themed ? "" : "border-t border-white/10"}`}>Â© {new Date().getFullYear()} Cartord</div>
    </footer>
  );
}

export function PublicLayout() {
  const { pathname } = useLocation();
  const isHome = pathname === "/";
  const themed = isHome || pathname === "/shop" || pathname.startsWith("/product/");

  return (
    <div className={`flex min-h-screen flex-col ${(isHome || pathname === "/about") ? "landing-theme home-page" : themed ? "landing-theme catalogue-theme fluid-backdrop" : "fluid-backdrop"}`}>
      {!isHome && <Navbar />}
      <main className="flex-1">
        <RouteContent><Outlet context={isHome ? <Navbar /> : undefined} /></RouteContent>
      </main>
      {isHome || themed ? <LandingFooter /> : <Footer />}
      <AssistantShortcut />
    </div>
  );
}
