import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Logo } from "../Logo";
import { Icon, type IconName } from "../ui/Icon";
import { LinkButton } from "../ui/Button";
import { useAuth } from "../../context/AuthContext";
import { useShop } from "../../context/ShopContext";
import { homeFor } from "../../lib/routes";
import { usePersisted } from "../../hooks/usePersisted";
import { AssistantShortcut } from "./AssistantShortcut";

const buyerMenu = [
  { to: "/buyer", label: "Dashboard", icon: "layout", end: true },
  { to: "/buyer/orders", label: "My Orders", icon: "clipboard" },
  { to: "/buyer/cart", label: "My Cart", icon: "cart" },
  { to: "/buyer/wishlist", label: "Wishlist", icon: "heart" },
  { to: "/buyer/notifications", label: "Notifications", icon: "bell" },
  { to: "/buyer/profile", label: "Settings", icon: "settings" },
] satisfies Array<{ to: string; label: string; icon: IconName; end?: boolean }>;

function Navbar({ darkMode, onToggleTheme }: { darkMode: boolean; onToggleTheme: () => void }) {
  const { status, role, logout } = useAuth();
  const { cartCount } = useShop();
  const [open, setOpen] = useState(false);
  const isHome = useLocation().pathname === "/";
  const isBuyer = status === "authed" && role === "buyer";

  const link = ({ isActive }: { isActive: boolean }) =>
    `rounded-full px-3 py-1.5 text-sm font-semibold transition-colors ${isActive ? (isHome ? "landing-soft" : "bg-white/15") : (isHome ? "landing-hover" : "hover:bg-white/10")}`;

  return (
    <header className={`sticky top-0 z-40 ${isHome ? "landing-header backdrop-blur" : "bg-brand-800 text-white"}`}>
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3.5 sm:px-6">
        <Logo dark={!isHome || darkMode} />
        <nav className={`hidden items-center gap-1 lg:flex ${isHome ? "absolute left-1/2 -translate-x-1/2 rounded-full border landing-border landing-soft p-1" : "ml-4"}`} aria-label="Main">
          {isHome && (
            <NavLink to="/" end className="landing-surface rounded-full px-4 py-2 text-sm font-bold shadow-sm">Home</NavLink>
          )}
          <NavLink to="/shop" className={link}>Shop</NavLink>
          <NavLink to="/signup?role=seller" className={link}>Sell</NavLink>
          {isHome && <a href="#faq" className="rounded-full px-3 py-1.5 text-sm font-semibold transition-colors landing-hover">FAQ</a>}
          {status !== "authed" && <NavLink to="/chat" className={link}>AI assistant</NavLink>}
        </nav>
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {role === "buyer" && (
            <Link to="/buyer/cart" className="relative rounded-full p-2 hover:bg-white/10" aria-label={`Cart, ${cartCount} items`}>
              <Icon name="cart" size={20} />
              {cartCount > 0 && (
                <span className={`absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full px-1 text-[11px] font-bold ${isHome ? "landing-yellow" : "bg-lime-400 text-ink"}`}>
                  {cartCount}
                </span>
              )}
            </Link>
          )}
          {isBuyer ? null : status === "authed" ? (
            <LinkButton to={homeFor(role)} variant={isHome ? "ghost" : "lime"} className={isHome ? "landing-yellow" : undefined} size="sm">Dashboard</LinkButton>
          ) : isHome ? (
            <>
              <Link to="/signup" className="rounded-full landing-yellow px-3 py-2 text-sm font-semibold transition-colors sm:px-4">Sign up</Link>
              <Link to="/signin" className="landing-secondary hidden rounded-full px-5 py-2 text-sm font-semibold transition-colors sm:inline-flex">Sign in</Link>
            </>
          ) : (
            <>
              <Link to="/signin" className="hidden px-3 text-sm font-semibold hover:underline sm:inline">Sign in</Link>
              <LinkButton to="/signup" variant="lime" size="sm">Get started</LinkButton>
            </>
          )}
          {isHome && (
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label="Dark mode"
              aria-pressed={darkMode}
              className="landing-hover landing-border grid h-8 w-8 shrink-0 place-items-center rounded-full border transition-colors sm:h-9 sm:w-9"
            >
              <Icon name={darkMode ? "sun" : "moon"} size={17} />
            </button>
          )}
          <button
            className={`rounded-full p-2 ${isHome ? "landing-hover" : "hover:bg-white/10"} ${isBuyer ? "" : "lg:hidden"}`}
            onClick={() => setOpen((o) => !o)}
            aria-label={isBuyer ? "Buyer menu" : "Menu"}
            aria-expanded={open}
          >
            <Icon name={open ? "x" : "menu"} size={20} />
          </button>
        </div>
      </div>
      {open && isBuyer && (
        <div className={`absolute right-4 top-full z-50 w-72 max-w-[calc(100vw-2rem)] rounded-2xl border p-3 shadow-xl sm:right-6 ${isHome ? "landing-border landing-surface" : "border-ink/10 bg-white text-ink"}`}>
          <nav className="space-y-1" aria-label="Buyer menu">
            {buyerMenu.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold ${
                    isActive ? (isHome ? "landing-soft" : "bg-brand-50 text-brand-800") : (isHome ? "landing-hover" : "hover:bg-ink/5")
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
            className={`mt-2 flex w-full items-center gap-3 border-t px-3 pt-3 text-left text-sm font-semibold ${isHome ? "landing-border landing-muted" : "border-ink/10 text-ink/70 hover:text-ink"}`}
          >
            <Icon name="logout" size={18} />
            Log out
          </button>
        </div>
      )}
      {open && !isBuyer && (
        <div className={`space-y-3 border-t px-4 py-4 ${isHome ? "landing-border lg:hidden" : "border-white/10 lg:hidden"}`}>
          <div className="flex flex-col gap-1">
            {isHome && <NavLink to="/" end className={link} onClick={() => setOpen(false)}>Home</NavLink>}
            <NavLink to="/shop" className={link} onClick={() => setOpen(false)}>Shop</NavLink>
            <NavLink to="/signup?role=seller" className={link} onClick={() => setOpen(false)}>Sell</NavLink>
            {status !== "authed" && <NavLink to="/chat" className={link} onClick={() => setOpen(false)}>AI assistant</NavLink>}
            {isHome && <a href="#faq" className="rounded-full px-3 py-1.5 text-sm font-semibold landing-hover" onClick={() => setOpen(false)}>FAQ</a>}
            {isHome && status !== "authed" && <NavLink to="/signin" className={link} onClick={() => setOpen(false)}>Sign in</NavLink>}
          </div>
        </div>
      )}
    </header>
  );
}

function Footer({ darkMode }: { darkMode: boolean }) {
  const isHome = useLocation().pathname === "/";
  const heading = `mb-3 text-sm font-bold ${isHome ? "landing-text" : "text-white"}`;
  const link = isHome ? "hover:underline" : "hover:text-white";
  return (
    <footer className={isHome ? "mx-4 mb-6 mt-6 rounded-[2rem] border landing-border landing-soft p-2 landing-muted sm:mx-auto sm:w-[calc(100%-3rem)] sm:max-w-5xl" : "mt-16 bg-ink text-white/70"}>
      <div className={`mx-auto grid max-w-7xl gap-8 px-4 sm:px-6 md:grid-cols-4 ${isHome ? "rounded-[1.5rem] border landing-border landing-surface py-8" : "py-12"}`}>
        <div className="md:col-span-2">
          <Logo dark={!isHome || darkMode} />
          <p className="mt-3 max-w-sm text-sm">An AI-powered marketplace where independent sellers and curious shoppers meet.</p>
        </div>
        <div>
          <h3 className={heading}>Marketplace</h3>
          <ul className="space-y-2 text-sm">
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
      <div className={`py-4 text-center text-xs ${isHome ? "" : "border-t border-white/10"}`}>© {new Date().getFullYear()} Cartord</div>
    </footer>
  );
}

export function PublicLayout() {
  const [darkMode, setDarkMode] = usePersisted("cartord.landing.dark-mode", false);
  const isHome = useLocation().pathname === "/";
  const darkLanding = isHome && darkMode;

  return (
    <div className={`flex min-h-screen flex-col ${isHome ? "landing-theme" : ""}`} data-theme={darkLanding ? "dark" : undefined}>
      <Navbar darkMode={darkLanding} onToggleTheme={() => setDarkMode((current) => !current)} />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer darkMode={darkLanding} />
      <AssistantShortcut />
    </div>
  );
}
