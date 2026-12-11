import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { Icon, type IconName } from "../components/ui/Icon";

const categories = [
  { title: "Furniture", query: "chair", position: "0%" },
  { title: "Tech essentials", query: "headphones", position: "50%" },
  { title: "Home & living", query: "bedding", position: "100%" },
];

const benefits: { icon: IconName; title: string; text: string }[] = [
  { icon: "store", title: "Independent sellers", text: "Discover products from small businesses." },
  { icon: "chat", title: "Personal shopping help", text: "Ask the Cartord assistant to find and compare products." },
  { icon: "wallet", title: "Wallet checkout", text: "Pay for orders using your Cartord wallet." },
];

const questions = [
  { question: "How do I find products?", answer: "Search by product name or ask the Cartord assistant to help narrow down your options." },
  { question: "Can I save products for later?", answer: "Sign in as a buyer and select the heart on a product to save it to your wishlist." },
  { question: "How do I pay for an order?", answer: "Cartord checks stock when you place an order and uses your buyer wallet for payment." },
  { question: "How do I start selling?", answer: "Create a seller account, then use your dashboard to list products and manage stock." },
];

const shopSearch = (query: string) => query ? `/shop?q=${encodeURIComponent(query)}` : "/shop";
const arrow = "grid h-9 w-9 shrink-0 place-items-center rounded-full landing-secondary";

export default function Landing() {
  const navigate = useNavigate();
  const navigation = useOutletContext<ReactNode>();
  const [q, setQ] = useState("");

  function search(event: FormEvent) {
    event.preventDefault();
    navigate(shopSearch(q.trim()));
  }

  return (
    <>
      {navigation}
      <div className="mx-auto max-w-7xl px-4 sm:px-8 lg:px-10">
        <section className="landing-entrance pb-8 pt-8 text-center sm:pb-12 sm:pt-12">
          <h1 className="mx-auto max-w-4xl text-balance text-[2.65rem] font-semibold leading-[1.04] tracking-[-0.065em] sm:text-6xl lg:text-7xl">
            Find pieces that fit the way you live
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-pretty text-sm leading-relaxed landing-muted sm:text-base">
            Shop furniture, tech, and everyday essentials from independent sellers on Cartord.
          </p>
          <form onSubmit={search} role="search" className="mx-auto mt-6 flex max-w-md items-center gap-2 rounded-full border landing-border landing-surface p-1.5 focus-within:ring-2 focus-within:ring-brand-500/30">
            <Icon name="search" size={17} className="ml-2 shrink-0 landing-muted" />
            <input value={q} onChange={(event) => setQ(event.target.value)} aria-label="Search products" placeholder="Search for products" type="search" className="min-w-0 flex-1 bg-transparent px-1 py-2 text-sm landing-placeholder focus:outline-none" />
            <button type="submit" className="rounded-full landing-secondary px-4 py-2.5 text-xs font-semibold sm:px-5">Search</button>
          </form>
        </section>

        <section aria-label="Explore the marketplace" className="grid gap-4 md:grid-cols-[minmax(0,3fr)_minmax(0,1fr)]">
          <Link to="/shop" className="group relative isolate flex min-h-[19rem] items-end overflow-hidden rounded-3xl bg-slate-700 p-4 sm:min-h-[25rem] sm:p-6">
            <img src="/cartord-editorial-living.jpg" alt="Slate-blue sofa and oak furniture in a sunlit living room" fetchPriority="high" className="absolute inset-0 -z-10 h-full w-full object-cover object-[50%_62%] motion-safe:transition-transform motion-safe:duration-500 motion-safe:group-hover:scale-[1.03]" />
            <span className="ml-auto inline-flex items-center gap-3 rounded-full bg-slate-950 px-2 py-1.5 pl-4 text-sm font-semibold text-white shadow-lg">
              Shop the marketplace
              <span className="grid h-8 w-8 place-items-center rounded-full bg-white text-slate-950"><Icon name="arrow" size={15} className="-rotate-45" /></span>
            </span>
          </Link>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-1 md:grid-rows-2">
            {[categories[0], categories[2]].map(({ title, query, position }) => (
              <Link key={query} to={shopSearch(query)} className="group flex min-h-0 flex-col overflow-hidden rounded-2xl landing-soft">
                <div aria-hidden="true" className="editorial-category-image min-h-24 flex-1 sm:min-h-32" style={{ backgroundPosition: `${position} 55%` }} />
                <div className="flex items-center justify-between gap-2 px-3 py-2.5 text-sm font-semibold">
                  {title}<Icon name="arrow" size={15} className="shrink-0 -rotate-45" />
                </div>
              </Link>
            ))}
          </div>
        </section>

        <ul className="my-12 grid gap-5 border-y landing-border py-7 text-center sm:grid-cols-3 sm:gap-7 lg:my-16">
          {benefits.map(({ icon, title, text }) => (
            <li key={title}>
              <Icon name={icon} size={22} className="mx-auto mb-2 landing-accent" />
              <p className="font-semibold tracking-tight">{title}</p>
              <p className="mx-auto mt-1 max-w-56 text-xs leading-relaxed landing-muted">{text}</p>
            </li>
          ))}
        </ul>

        <section aria-labelledby="category-heading" className="pb-14 sm:pb-20">
          <div className="mb-6 text-center">
            <h2 id="category-heading" className="text-3xl font-semibold tracking-tight sm:text-4xl">Explore the marketplace</h2>
            <div className="mt-4 flex flex-wrap justify-center gap-2 text-xs font-semibold">
              <Link to="/shop" className="rounded-full px-4 py-2 landing-secondary">All products</Link>
              {categories.map(({ title, query }) => (
                <Link key={query} to={shopSearch(query)} className="rounded-full border landing-border px-4 py-2 landing-hover">{title}</Link>
              ))}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            {categories.map(({ title, query, position }) => (
              <Link key={query} to={shopSearch(query)} className="group overflow-hidden rounded-2xl border landing-border landing-surface">
                <div className="overflow-hidden landing-soft">
                  <div aria-hidden="true" className="editorial-category-image aspect-[4/3] motion-safe:transition-transform motion-safe:duration-500 motion-safe:group-hover:scale-[1.04]" style={{ backgroundPosition: `${position} 55%` }} />
                </div>
                <div className="flex items-center justify-between gap-2 p-3 font-semibold sm:p-4">
                  {title}<span className={arrow}><Icon name="arrow" size={16} className="-rotate-45" /></span>
                </div>
              </Link>
            ))}
          </div>
        </section>

        <section id="faq" aria-labelledby="faq-heading" className="grid scroll-mt-20 items-start gap-7 border-t landing-border py-10 md:grid-cols-[0.85fr_1.15fr] md:gap-14 sm:py-14">
          <div>
            <h2 id="faq-heading" className="text-3xl font-semibold tracking-tight sm:text-4xl">Shopping on Cartord</h2>
            <p className="mt-3 max-w-sm text-sm leading-relaxed landing-muted">Find what you need, compare your options, and shop from independent sellers.</p>
          </div>
          <div className="divide-y landing-divide border-y landing-border">
            {questions.map(({ question, answer }) => (
              <details key={question} className="group">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-4 text-sm font-semibold [&::-webkit-details-marker]:hidden">
                  {question}
                  <Icon name="plus" size={17} className="shrink-0 group-open:hidden" />
                  <Icon name="minus" size={17} className="hidden shrink-0 group-open:block" />
                </summary>
                <p className="max-w-lg pb-4 pr-5 text-sm leading-relaxed landing-muted">{answer}</p>
              </details>
            ))}
          </div>
        </section>

        <section aria-labelledby="assistant-heading" className="relative isolate mb-10 overflow-hidden rounded-3xl bg-slate-900 px-6 py-14 text-white sm:mb-16 sm:px-12 sm:py-20">
          <img src="/cartord-editorial-living.jpg" alt="" loading="lazy" className="absolute inset-0 -z-20 h-full w-full object-cover object-[50%_72%]" />
          <div className="absolute inset-0 -z-10 bg-gradient-to-r from-slate-950/95 via-slate-950/65 to-slate-950/25" />
          <h2 id="assistant-heading" className="max-w-md text-balance text-3xl font-semibold tracking-tight sm:text-5xl">Find the right piece with a little help.</h2>
          <div className="mt-6 flex flex-wrap gap-2 text-sm font-semibold">
            <Link to="/chat" className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2.5 text-slate-950 hover:bg-blue-100"><Icon name="chat" size={16} /> Ask the assistant</Link>
            <Link to="/signup?role=seller" className="inline-flex items-center gap-2 rounded-full border border-white/60 px-4 py-2.5 text-white hover:bg-white/15">Start selling <Icon name="arrow" size={15} /></Link>
          </div>
        </section>
      </div>
    </>
  );
}
