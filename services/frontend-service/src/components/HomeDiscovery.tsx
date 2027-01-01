import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Icon } from "./ui/Icon";
import { searchApi } from "../api/search";
import { useAsync } from "../hooks/useAsync";
import { money } from "../lib/format";

const prompts = ["Search for mid-century sofas...", "Search for wireless headphones...", "Ask AI for desk setup ideas..."];
export function LivingSearch() {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [focused, setFocused] = useState(false);
  const [index, setIndex] = useState(0);
  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (focused || query) return;
    const timer = window.setInterval(() => { if (!motion.matches && !document.hidden) setIndex((value) => (value + 1) % prompts.length); }, 3000);
    return () => window.clearInterval(timer);
  }, [focused, query]);
  function submit(event: FormEvent) {
    event.preventDefault();
    navigate(query.trim() ? `/shop?q=${encodeURIComponent(query.trim())}` : "/shop");
  }
  return <div className="home-search-group">
    <form onSubmit={submit} role="search" className="home-living-search mx-auto mt-6 flex max-w-xl items-center gap-2 rounded-full border landing-border landing-surface p-1.5">
      <Icon name="search" size={17} className="ml-2 shrink-0 landing-muted" />
      <input aria-label="Search products" type="search" value={query} onChange={(event) => setQuery(event.target.value)} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} placeholder={prompts[index]} className="min-w-0 flex-1 bg-transparent px-1 py-2 text-sm landing-placeholder focus:outline-none" />
      <Link to="/chat" aria-label="Ask the AI assistant" title="Ask the AI assistant" className="home-ai-link rounded-full p-2"><span aria-hidden="true">✦</span></Link>
      <button type="submit" className="rounded-full landing-secondary px-4 py-2.5 text-xs font-semibold sm:px-5">Search</button>
    </form>
    <div className="mt-4 flex flex-wrap justify-center gap-2" aria-label="Quick product searches">
      {[["Sofas", "sofa"], ["Tech", "headphones"], ["Minimalist", "minimalist"], ["Lighting", "lamp"]].map(([label, query]) => <Link key={label} to={`/shop?q=${query}`} className="home-quick-chip rounded-full border landing-border px-3 py-1.5 text-xs landing-muted">{label}</Link>)}
    </div>
  </div>;
}

const spots = [
  {name:"Sofas",query:"sofa",match:/sofa|couch/i,x:"35%",y:"53%"},
  {name:"Lighting",query:"lamp",match:/lamp|light/i,x:"76%",y:"33%"},
  {name:"Coffee tables",query:"coffee table",match:/coffee table/i,x:"57%",y:"76%"},
];
export function LivingRoom() {
  const [active, setActive] = useState<string | null>(null);
  const catalogue = useAsync((signal) => searchApi.all(signal), []);
  return <div className="home-living-photo group relative isolate min-h-[19rem] overflow-hidden rounded-3xl bg-neutral-700 sm:min-h-[25rem]" onKeyDown={(event) => { if (event.key === "Escape") { setActive(null); (event.target as HTMLElement).blur(); } }}>
    <img src="/cartord-editorial-living.jpg" alt="Slate-blue sofa and oak furniture in a sunlit living room" fetchPriority="high" className="absolute inset-0 -z-10 h-full w-full object-cover object-[50%_62%]" />
    {spots.map((spot) => {
      const product = catalogue.data?.find((item) => spot.match.test(item.name) && item.available_quantity > 0);
      return <div key={spot.query} className={`home-hotspot ${active === spot.query ? "is-open" : ""}`} style={{left:spot.x,top:spot.y}} onMouseEnter={() => setActive(spot.query)} onMouseLeave={() => setActive(null)} onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setActive(null); }}>
        <button type="button" className="home-hotspot-dot" aria-label={`Explore ${spot.name.toLowerCase()}`} aria-expanded={active === spot.query} aria-controls={`spot-${spot.x}`} onFocus={() => setActive(spot.query)} onClick={() => setActive(spot.query)}><span /></button>
        <div className="home-hotspot-card" id={`spot-${spot.x}`} hidden={active !== spot.query}>
          <small>Inspired by this room</small>
          <strong>{product?.name ?? spot.name}</strong>
          <span>{product ? money(product.unit_price) : "Explore the catalogue"}</span>
          <Link to={product ? `/product/${encodeURIComponent(product.sku)}` : `/shop?q=${encodeURIComponent(spot.query)}`} aria-label={`Browse ${product?.name ?? spot.name}`}>Explore <span aria-hidden="true">→</span></Link>
        </div>
      </div>;
    })}
    <div className="home-photo-caption"><span className="home-collection"><span aria-hidden="true">●</span> Featured Collection · Autumn Living</span><Link to="/shop" className="home-photo-shop">Shop the marketplace <span aria-hidden="true">↗</span></Link></div>
  </div>;
}
