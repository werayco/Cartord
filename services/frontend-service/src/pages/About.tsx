import { Link } from "react-router-dom";
import { Icon, type IconName } from "../components/ui/Icon";

const creatorPhoto = "";
const repository = "https://github.com/werayco/Cartord";
const steps: { title: string; description: string; to: string; action: string; icon: IconName }[] = [
  { title: "Find something you like", description: "Start in the shop. Browse products and open a product page to learn more before adding it to your cart.", to: "/shop", action: "Explore the shop", icon: "search" },
  { title: "Make it your own", description: "Create a buyer account to manage your cart, saved products, orders, and wallet from your dashboard.", to: "/signup", action: "Create an account", icon: "user" },
  { title: "Ask along the way", description: "Open the chat icon for shopping and account help. Add your Groq API key when prompted for the full chatbot experience.", to: "/chat", action: "Meet the assistant", icon: "chat" },
  { title: "Bring your store", description: "Choose a seller account to add products, manage inventory, and keep track of orders from the seller dashboard.", to: "/signup?role=seller", action: "Start selling", icon: "store" },
];

export default function About() {
  return (
    <div className="about-page mx-auto max-w-7xl px-5 pb-8 pt-10 text-ink sm:px-8 sm:pt-16 lg:px-10">
      <nav aria-label="On this page" className="mb-10 flex flex-wrap gap-x-6 gap-y-3 text-sm font-semibold text-ink/60">
        <a href="#about-cartord" className="hover:text-ink hover:underline">The platform</a>
        <a href="#logo-story" className="hover:text-ink hover:underline">The logo</a>
        <a href="#creator" className="hover:text-ink hover:underline">The creator</a>
        <a href="#getting-started" className="hover:text-ink hover:underline">Getting started</a>
        <a href="#source-code" className="hover:text-ink hover:underline">The code</a>
      </nav>

      <section id="about-cartord" aria-labelledby="about-heading" className="scroll-mt-24 grid gap-8 border-b border-ink/10 pb-14 lg:grid-cols-[1.2fr_1fr] lg:gap-16 lg:pb-20">
        <div>
          <p className="mb-5 text-xs font-semibold uppercase tracking-[0.16em] text-accent">About Cartord</p>
          <h1 id="about-heading" className="max-w-2xl text-4xl font-semibold leading-[1.08] tracking-[-0.05em] sm:text-5xl lg:text-6xl">Shopping, with a little more <span className="text-accent">connection.</span></h1>
          <p className="mt-6 max-w-xl text-base leading-relaxed text-ink/65 sm:text-lg">A place for curious shoppers, independent sellers, and an AI assistant that helps you find your way.</p>
          <Link to="/shop" className="about-primary mt-8 inline-flex items-center gap-3 rounded-lg bg-fixed-ink px-5 py-3 text-sm font-semibold text-white hover:opacity-85">Explore Cartord <Icon name="arrow" size={16} /></Link>
        </div>
        <div className="self-end rounded-3xl border border-ink/10 bg-surface p-7 sm:p-9">
          <h2 className="text-xl font-semibold tracking-tight">What does Cartord mean?</h2>
          <p className="mt-4 text-lg font-semibold tracking-tight">Cart + Order = Cartord.</p>
          <p className="mt-2 leading-relaxed text-ink/65">The name combines two words at the heart of shopping: &ldquo;Cart&rdquo; and &ldquo;Order&rdquo;.</p>
          <p className="mt-4 leading-relaxed text-ink/65">Cartord is an AI-assisted commerce platform. It brings product discovery, shopping carts, orders, and payments into one experience, with tools for buyers and sellers.</p>
          <p className="mt-4 leading-relaxed text-ink/65">For shoppers, it is a way to explore products and get help along the way. For sellers, it is a place to manage a store and the work behind each order.</p>
          <div className="mt-6 flex flex-wrap gap-2 text-xs font-medium"><span className="rounded-full bg-ink/5 px-3 py-2">Discover</span><span className="rounded-full bg-ink/5 px-3 py-2">Shop</span><span className="rounded-full bg-ink/5 px-3 py-2">Sell</span><span className="rounded-full bg-ink/5 px-3 py-2">Ask</span></div>
        </div>
      </section>

      <section id="logo-story" aria-labelledby="logo-heading" className="scroll-mt-24 grid gap-8 border-b border-ink/10 py-14 md:grid-cols-[0.7fr_1.3fr] md:items-center lg:gap-20 lg:py-20">
        <figure className="flex flex-col items-center gap-5 rounded-3xl border border-ink/10 bg-surface p-8 sm:p-12">
          <img src="/cartord-icon.svg" alt="Cartord symbol: two interlocking green trapezoidal shopping-cart basket shapes" width={192} height={192} className="h-40 w-40 sm:h-48 sm:w-48" />
          <figcaption className="text-center text-sm text-ink/55">Two baskets. One connected symbol.</figcaption>
        </figure>
        <div>
          <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-accent">The logo, explained</p>
          <h2 id="logo-heading" className="text-3xl font-semibold tracking-[-0.04em] sm:text-4xl">A shopping cart, simplified.</h2>
          <p className="mt-5 leading-relaxed text-ink/65">The logo begins with the slanted basket of a shopping cart. Removing the handle and wheels leaves a stylized trapezoidal shape. Two copies interlock, with one inverted, to form Cartord's symbol.</p>
          <p className="mt-4 leading-relaxed text-ink/65">That connection to the shopping cart reflects Cartord's identity as a commerce and marketplace platform.</p>
          <p className="mt-4 leading-relaxed text-ink/65">Ray designed the logo too. Alongside ML/AI engineering, he has a background in graphic design.</p>
          <a href="https://bit.ly/raycodesigns" target="_blank" rel="noopener noreferrer" className="mt-6 inline-flex items-center gap-2 text-sm font-semibold underline underline-offset-4">Explore Ray's design portfolio <Icon name="arrow" size={14} className="-rotate-45" /></a>
        </div>
      </section>

      <section id="creator" aria-labelledby="creator-heading" className="scroll-mt-24 grid gap-10 border-b border-ink/10 py-14 md:grid-cols-[0.7fr_1.3fr] md:items-center lg:gap-20 lg:py-20">
        <div className="flex flex-col items-center gap-4">
          <div className="flex h-56 w-56 items-center justify-center overflow-hidden rounded-full border border-dashed border-ink/25 bg-ink/5 sm:h-64 sm:w-64">
            {creatorPhoto ? <img src={creatorPhoto} alt="Ayodeji Ray, creator of Cartord" className="h-full w-full object-cover" /> : <div role="img" aria-label="Photo placeholder for Ayodeji Ray" className="flex flex-col items-center gap-3 text-ink/40"><Icon name="user" size={56} /><span className="text-xs font-medium">Photo coming soon</span></div>}
          </div>
          <p className="text-xs font-medium text-ink/50">The person behind Cartord</p>
        </div>
        <div>
          <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-accent">About the creator</p>
          <h2 id="creator-heading" className="text-3xl font-semibold tracking-[-0.04em] sm:text-4xl">Hi, I'm Ray.</h2>
          <p className="mt-5 max-w-xl leading-relaxed text-ink/65">I'm an ML/AI engineer and designer, and the creator of Cartord.</p>
          <p className="mt-4 max-w-xl leading-relaxed text-ink/65">My work brings together ML/AI engineering and a background in graphic design. Cartord is where those interests meet: a commerce platform whose experience, systems, and visual identity I created. Read my resume, explore my work on GitHub, or connect with me on LinkedIn.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <a href="https://bit.ly/4h0oFle" target="_blank" rel="noopener noreferrer" className="about-primary inline-flex items-center gap-2 rounded-lg bg-fixed-ink px-5 py-3 text-sm font-semibold text-white hover:opacity-85">View my resume <Icon name="arrow" size={14} className="-rotate-45" /></a>
            <a href="https://www.linkedin.com/in/ayodeji-ray-a27547220" target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 rounded-lg border border-ink/20 px-5 py-3 text-sm font-semibold hover:bg-ink/5">LinkedIn <Icon name="arrow" size={14} className="-rotate-45" /></a>
            <a href="https://github.com/werayco" target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 rounded-lg border border-ink/20 px-5 py-3 text-sm font-semibold hover:bg-ink/5">GitHub profile <Icon name="arrow" size={14} className="-rotate-45" /></a>
          </div>
        </div>
      </section>

      <section id="getting-started" aria-labelledby="guide-heading" className="scroll-mt-24 py-14 lg:py-20">
        <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-accent">Find your way around</p>
        <h2 id="guide-heading" className="text-3xl font-semibold tracking-[-0.04em] sm:text-4xl">A few places to start.</h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((step, index) => <article key={step.title} className="flex flex-col rounded-2xl border border-ink/10 bg-surface p-6">
            <div className="mb-7 flex items-center justify-between"><Icon name={step.icon} size={24} className="text-accent" /><span className="text-xs font-medium text-ink/35">0{index + 1}</span></div>
            <h3 className="text-lg font-semibold tracking-tight">{step.title}</h3>
            <p className="mb-7 mt-3 text-sm leading-relaxed text-ink/65">{step.description}</p>
            <Link to={step.to} className="mt-auto inline-flex items-center gap-2 text-sm font-semibold hover:underline">{step.action} <Icon name="arrow" size={14} /></Link>
          </article>)}
        </div>
      </section>

      <section id="source-code" aria-labelledby="source-heading" className="about-source scroll-mt-24 rounded-3xl border border-transparent bg-fixed-ink px-7 py-10 text-white sm:p-10 lg:flex lg:items-center lg:justify-between lg:gap-10">
        <div><h2 id="source-heading" className="text-3xl font-semibold tracking-[-0.04em]">Explore how Cartord works.</h2><p className="mt-4 max-w-xl text-sm leading-relaxed text-white/65">Cartord is open-source software. The public GitHub repository contains the application code and documentation. Start with the README for the architecture, setup, and a guide to running the project.</p></div>
        <div className="mt-7 flex shrink-0 flex-wrap gap-3 lg:mt-0">
          <a href={repository} target="_blank" rel="noopener noreferrer" className="about-primary rounded-lg bg-white px-5 py-3 text-sm font-semibold text-fixed-ink hover:bg-neutral-200">GitHub repository</a>
          <a href={`${repository}#readme`} target="_blank" rel="noopener noreferrer" className="rounded-lg border border-white/25 px-5 py-3 text-sm font-semibold hover:bg-white/10">Read the project guide</a>
        </div>
      </section>
    </div>
  );
}
