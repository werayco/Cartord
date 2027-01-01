import { ThemeToggle } from "../ui/ThemeToggle";
import { SidebarDrawer } from "./SidebarDrawer";
import { RouteContent } from "./RouteContent";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { Logo } from "../Logo";
import { Icon, type IconName } from "../ui/Icon";
import { LinkButton } from "../ui/Button";
import { useAuth } from "../../context/AuthContext";
import { useOnboarding } from "../../context/OnboardingContext";
import { initials } from "../../lib/format";
import { AssistantShortcut } from "./AssistantShortcut";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
}

type Variant = "buyer" | "seller" | "admin";

const tone: Record<Variant, { active: string; badge: string; label: string }> = {
  buyer: { active: "bg-brand-50 text-accent", badge: "bg-surface text-ink/70", label: "Buyer" },
  seller: { active: "bg-brand-50 text-accent", badge: "bg-surface text-ink/70", label: "Seller" },
  admin: { active: "bg-brand-600 text-white", badge: "bg-brand-50 text-accent", label: "Administrator" },
};

export function DashboardLayout({ variant, nav }: { variant: Variant; nav: NavItem[] }) {
  const { user, logout } = useAuth();
  const { profile } = useOnboarding();
  const displayName = (variant === "buyer" || variant === "seller") ? profile?.preferred_name.trim() || user?.name || user?.username : user?.name || user?.username;
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [scrolled, setScrolled] = useState(() => window.scrollY > 16);

  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 16);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);

  const t = tone[variant];
  const light = variant !== "admin";
  const hover = light ? "hover:bg-ink/5" : "hover:bg-white/10";

  const renderSidebar = (compact = false) => (
    <div className={`dashboard-sidebar-panel flex h-full min-w-0 flex-col overflow-y-auto py-4 text-ink/80 ${compact ? "px-2" : "px-4"}`}>
      {compact ? (
        <button type="button" onClick={() => setCollapsed(false)} title="Open sidebar" aria-label="Open sidebar" aria-controls="dashboard-sidebar" aria-expanded={false} className="chat-rail-logo relative mx-auto grid h-12 w-12 shrink-0 place-items-center rounded-full hover:bg-ink/10">
          <img src="/cartord-icon.svg" alt="" className="chat-rail-mark w-8" />
          <Icon name="panelLeft" size={22} className="chat-rail-expand absolute" />
        </button>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 py-2">
          <Logo to={`/${variant}`} />
          <button type="button" onClick={() => setOpen(false)} className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-ink/70 hover:bg-ink/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 lg:hidden" aria-label="Close menu"><Icon name="x" size={20} /></button>
          <button type="button" onClick={() => setCollapsed(true)} className="hidden rounded-full p-2 text-ink/60 hover:bg-ink/10 lg:inline-flex" aria-label="Collapse sidebar" aria-controls="dashboard-sidebar" aria-expanded={true}><Icon name="panelLeft" size={20} /></button>
          {variant === "admin" && (
            <span className="mt-3 inline-block rounded-full bg-brand-600 px-2.5 py-0.5 text-xs font-bold text-white">
              Admin console
            </span>
          )}
        </div>
      )}
      <nav className="mb-2 mt-6 flex-1 space-y-1" aria-label={`${t.label} navigation`}>
        {nav.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            aria-label={compact ? item.label : undefined}
            title={compact ? item.label : undefined}
            onClick={() => setOpen(false)}
            className={({ isActive }) =>
              `flex items-center rounded-full py-3 text-sm font-medium transition-colors ${compact ? "justify-center" : "gap-3 px-3"} ${
                isActive ? "bg-ink/10 text-ink" : "hover:bg-ink/5"
              }`
            }
          >
            <Icon name={item.icon} size={compact ? 22 : 20} className="shrink-0" />
            {!compact && item.label}
          </NavLink>
        ))}
      </nav>
      {variant === "buyer" && (compact ? (
        <Link to="/signup?role=seller" title="Start selling" aria-label="Start selling" className={`mb-1 grid shrink-0 place-items-center rounded-xl py-2.5 ${hover}`}>
          <Icon name="store" size={18} />
        </Link>
      ) : (
        <div className="mb-3 rounded-xl border border-brand-100 bg-brand-50 p-3 text-sm text-ink">
          <p className="font-bold">Become a seller</p>
          <p className="mt-1 text-xs text-ink/65">Reach customers across the marketplace.</p>
          <LinkButton to="/signup?role=seller" size="sm" className="mt-3 w-full">
            Start selling
          </LinkButton>
        </div>
      ))}
      <button
        type="button"
        onClick={logout}
        title={compact ? "Log out" : undefined}
        aria-label={compact ? "Log out" : undefined}
        className={`flex shrink-0 items-center rounded-xl py-2.5 text-sm font-semibold ${compact ? "justify-center" : "gap-3 px-3"} ${hover}`}
      >
        <Icon name="logout" size={18} /> {!compact && "Log out"}
      </button>
      <div className={`mt-3 flex items-center gap-3 ${compact ? "justify-center" : "px-2"}`}>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand-600 text-xs font-bold text-white">
          {user?.profile_picture_url ? <img src={user.profile_picture_url} alt="" className="h-full w-full object-cover" /> : initials(user?.name || user?.username || "?")}
        </span>
        {!compact && <span className="truncate text-base font-medium">{displayName || "Account"}</span>}
      </div>
    </div>
  );

  return (
    <div
      className={`fluid-backdrop dashboard-theme dashboard-grid min-h-screen lg:grid ${light ? "bg-canvas" : ""}`}
      data-light={light}
      data-collapsed={collapsed}
    >
      <aside id="dashboard-sidebar" className="sidebar-clip sticky top-0 hidden h-dvh lg:block">
        <div className="dashboard-sidebar-content h-full">{renderSidebar(collapsed)}</div>
      </aside>

      <SidebarDrawer open={open} label="Dashboard navigation" onClose={() => setOpen(false)}>{renderSidebar()}</SidebarDrawer>

      <div className="min-w-0">
        <header data-scrolled={scrolled} className={`dashboard-header sticky top-0 z-30 flex items-center gap-3 px-4 py-3 ${light ? "" : "sm:px-8"}`}>
          <button aria-expanded={open} className="rounded-full p-2 hover:bg-ink/5 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Icon name="menu" size={20} />
          </button>
          <div className="ml-auto flex items-center gap-3">
            {variant !== "admin" && (
              <Link to="/shop" className="hidden rounded-full p-2 hover:bg-ink/5 sm:block" aria-label="Browse products">
                <Icon name="search" size={20} />
              </Link>
            )}
            <ThemeToggle />
            {variant === "buyer" && <Link to="/buyer/orders" className="rounded-full p-2 hover:bg-ink/5" aria-label="Order updates" title="Order updates"><Icon name="bell" size={20} /></Link>}
            <span className={`hidden rounded-full px-2.5 py-1 text-xs font-bold sm:inline ${t.badge}`}>{t.label}</span>
            <span className="flex items-center gap-2 text-sm font-semibold">
              <span className="flex h-9 w-9 items-center justify-center overflow-hidden rounded-full bg-brand-600 text-xs font-bold text-white">
                {user?.profile_picture_url ? <img src={user.profile_picture_url} alt="Profile" className="h-full w-full object-cover" /> : initials(user?.name || user?.username || "?")}
              </span>
              <span className="hidden max-w-[10rem] truncate sm:inline">{displayName}</span>
            </span>
          </div>
        </header>
        <main className={light ? "px-4 pb-6 pt-2 lg:px-3" : "px-4 py-8 sm:px-8"}>
          <RouteContent><Outlet /></RouteContent>
        </main>
      </div>
      <AssistantShortcut />
    </div>
  );
}
