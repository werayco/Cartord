import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "../components/ui/Icon";

const benefits: Array<{ icon: IconName; title: string; text: string }> = [
  { icon: "shield", title: "Secure payments", text: "Orders are checked for stock and paid from your wallet." },
  { icon: "truck", title: "Reliable fulfilment", text: "Stock is reserved the moment you order." },
  { icon: "chat", title: "Ask, don't scroll", text: "The AI assistant finds and compares products for you." },
  { icon: "store", title: "Independent sellers", text: "Small businesses list and manage their own stock." },
];

const questions = [
  { question: "How do I find products?", answer: "Search the marketplace by product name, or ask the Cartord assistant to help narrow down your options." },
  { question: "Can I save products for later?", answer: "Sign in as a buyer and select the heart on a product to save it to your wishlist." },
  { question: "How do I pay for an order?", answer: "Cartord checks stock when you place an order and uses your buyer wallet for payment." },
  { question: "How do I start selling?", answer: "Create a seller account, then use your dashboard to add products and manage stock." },
];

export default function Landing() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const previewRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const preview = previewRef.current;
    if (!preview) return;

    let frame = 0;
    const update = () => {
      frame = 0;
      const viewport = window.innerHeight;
      const top = preview.getBoundingClientRect().top;
      const progress = Math.min(1, Math.max(0, (viewport * 0.82 - top) / (viewport * 0.56)));
      preview.style.setProperty("--landing-phone-rise", `${-progress * 64}px`);
    };
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };

    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, []);
  const go = (e: FormEvent) => {
    e.preventDefault();
    navigate(q.trim() ? `/shop?q=${encodeURIComponent(q.trim())}` : "/shop");
  };

  return (
    <div className="landing-bubbles relative isolate overflow-clip px-4 sm:px-6">
      <section className="landing-entrance mx-auto max-w-5xl pb-12 pt-14 text-center sm:pb-14 sm:pt-20">
        <h1 className="mx-auto max-w-3xl text-balance text-[2.5rem] font-light leading-[1.08] tracking-[-0.055em] sm:text-6xl lg:text-7xl">
          Discover your next find
          <span className="mt-1 block landing-accent">on Cartord</span>
        </h1>
        <p className="mx-auto mt-6 max-w-xl text-pretty text-base leading-relaxed landing-muted sm:text-lg">
          Browse products from independent sellers or ask the Cartord assistant to help you find what you need.
        </p>
        <form onSubmit={go} role="search" className="mx-auto mt-8 flex max-w-2xl gap-2 rounded-full border landing-border landing-surface p-1.5 shadow-card transition-shadow focus-within:ring-2 focus-within:ring-brand-500/30 sm:p-2">
          <div className="flex min-w-0 flex-1 items-center gap-2 px-2.5 sm:gap-3 sm:px-3.5">
            <Icon name="search" size={20} className="shrink-0 landing-accent" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              aria-label="Search products"
              placeholder="Search for products"
              className="min-w-0 flex-1 bg-transparent py-3.5 text-base landing-placeholder focus:outline-none"
            />
          </div>
          <button className="shrink-0 rounded-full landing-yellow px-4 text-sm font-bold transition-colors sm:px-7">Search</button>
        </form>
        <div className="mt-6 flex flex-wrap justify-center gap-2 text-sm font-semibold landing-accent">
          <Link to="/shop" className="landing-link landing-secondary"><Icon name="store" size={16} /> Browse marketplace</Link>
          <Link to="/chat" className="landing-link landing-hover"><Icon name="chat" size={16} /> Ask the assistant</Link>
          <Link to="/signup?role=seller" className="landing-link landing-hover"><Icon name="arrow" size={16} /> Start selling</Link>
        </div>
      </section>

      <figure ref={previewRef} className="landing-preview landing-preview-entrance mx-auto max-w-5xl overflow-hidden rounded-[2rem] border landing-border px-4">
        <div className="landing-phone-stage relative mx-auto flow-root max-w-3xl pt-9 sm:pt-12" aria-hidden="true">
          <div className="landing-phone relative z-10 mx-auto flex min-h-[25rem] w-full max-w-[19rem] flex-col sm:min-h-[27rem] rounded-[2.25rem] border-[5px] landing-frame landing-surface px-4 pb-3 pt-3 shadow-2xl sm:px-5">
            <div className="mx-auto h-1.5 w-14 rounded-full landing-handle" />
            <div className="mt-5 flex items-center gap-3 border-b landing-border pb-4">
              <span className="grid h-9 w-9 place-items-center rounded-xl landing-soft landing-accent"><Icon name="chat" size={18} /></span>
              <div>
                <p className="text-sm font-bold">Cartord assistant</p>
                <p className="text-xs landing-muted">Product search</p>
              </div>
            </div>
            <div className="space-y-3 pt-4 text-sm">
              <div className="ml-auto max-w-[88%] rounded-2xl rounded-br-sm bg-brand-800 px-3.5 py-2.5 text-white">Help me find a wireless mouse for work.</div>
              <div className="max-w-[92%] rounded-2xl rounded-bl-sm landing-soft px-3.5 py-2.5 landing-text">What matters most to you: quiet clicks, battery life, or price?</div>
            </div>
            <div className="mt-auto pt-5">
              <div className="landing-muted flex items-center justify-between gap-2 rounded-full border landing-border px-3 py-2 text-xs">
                Ask about a product
                <Icon name="send" size={14} />
              </div>
              <div className="landing-handle mx-auto mt-3 h-1 w-20 rounded-full" />
            </div>
          </div>
          <div className="absolute bottom-9 left-2 z-20 hidden -rotate-6 items-center gap-3 rounded-2xl border landing-border landing-surface px-4 py-3 shadow-card sm:flex lg:left-12">
            <span className="grid h-10 w-10 place-items-center rounded-xl landing-yellow-soft"><Icon name="search" size={19} /></span>
            <p className="text-sm font-bold">Find products</p>
          </div>
          <div className="absolute right-2 top-[6.5rem] z-20 hidden rotate-6 items-center gap-3 rounded-2xl border landing-border landing-surface px-4 py-3 shadow-card sm:flex lg:right-10">
            <span className="grid h-10 w-10 place-items-center rounded-xl landing-soft landing-accent"><Icon name="store" size={19} /></span>
            <p className="text-sm font-bold">Independent sellers</p>
          </div>
        </div>
        <figcaption className="sr-only">Example conversation with the Cartord shopping assistant.</figcaption>
      </figure>

      <section aria-labelledby="shopping-heading" className="mx-auto grid max-w-5xl items-center gap-8 py-16 sm:py-24 lg:grid-cols-[1fr_0.9fr] lg:gap-14">
        <div>
          <h2 id="shopping-heading" className="text-balance text-3xl font-extrabold tracking-tight sm:text-4xl">From finding it to ordering it</h2>
          <p className="mt-3 max-w-md leading-relaxed landing-muted">Explore products from independent sellers and get help comparing options along the way.</p>
          <ul className="mt-6 space-y-2.5">
            {benefits.map((benefit) => (
              <li key={benefit.title} className="flex items-center gap-3 rounded-2xl border landing-border landing-soft px-3 py-2.5 sm:rounded-full">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full landing-surface landing-accent"><Icon name={benefit.icon} size={18} /></span>
                <span className="text-sm">
                  <span className="block font-bold">{benefit.title}</span>
                  <span className="block leading-relaxed landing-muted">{benefit.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="landing-preview rounded-[2rem] border landing-border p-5 sm:p-10">
          <div className="mx-auto max-w-sm rounded-3xl border landing-border landing-surface p-5 shadow-card sm:p-7">
            <span className="grid h-11 w-11 place-items-center rounded-full landing-soft landing-accent"><Icon name="cart" size={20} /></span>
            <h3 className="mt-4 text-xl font-extrabold tracking-tight">Your shopping checklist</h3>
            <ol className="mt-4 divide-y landing-divide border-y landing-border text-sm font-semibold">
              <li className="flex items-center gap-3 py-3"><Icon name="search" size={17} className="landing-accent" /> Find a product</li>
              <li className="flex items-center gap-3 py-3"><Icon name="heart" size={17} className="landing-accent" /> Save it to your wishlist</li>
              <li className="flex items-center gap-3 py-3"><Icon name="wallet" size={17} className="landing-accent" /> Check out with your wallet</li>
            </ol>
            <Link to="/shop" className="landing-link mt-5 landing-yellow text-sm font-bold">Browse products <Icon name="arrow" size={16} /></Link>
          </div>
        </div>
      </section>

      <section id="faq" aria-labelledby="faq-heading" className="mx-auto max-w-3xl scroll-mt-24 pb-8 sm:pb-12">
        <h2 id="faq-heading" className="text-center text-3xl font-extrabold tracking-tight sm:text-4xl">Frequently asked questions</h2>
        <div className="mt-6 space-y-2.5 sm:mt-8">
          {questions.map(({ question, answer }) => (
            <details key={question} className="group rounded-2xl border landing-border landing-surface p-1">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl landing-soft px-4 py-2.5 text-sm font-bold transition-colors landing-hover [&::-webkit-details-marker]:hidden">
                {question}
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg landing-surface landing-text landing-faq-icon">
                  <Icon name="plus" size={18} className="group-open:hidden" />
                  <Icon name="minus" size={18} className="hidden group-open:block" />
                </span>
              </summary>
              <p className="px-4 pb-4 pt-3 text-sm leading-relaxed landing-muted">{answer}</p>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
