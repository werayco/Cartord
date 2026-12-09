import { Outlet } from "react-router-dom";
import { Logo } from "../Logo";
import { Icon, type IconName } from "../ui/Icon";

const highlights: { icon: IconName; text: string }[] = [
  { icon: "store", text: "Find products from independent sellers" },
  { icon: "chat", text: "Compare options with the Cartord assistant" },
  { icon: "package", text: "Manage listings and stock from your dashboard" },
];

export function AuthLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <header className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-6 lg:px-10">
        <Logo />
      </header>
      <main className="mx-auto grid w-full max-w-7xl flex-1 items-center gap-10 px-4 pb-12 pt-4 sm:px-6 lg:grid-cols-2 lg:gap-16 lg:px-10 lg:py-10">
        <aside className="landing-preview hidden rounded-[2rem] border border-brand-100 p-10 lg:block xl:p-14">
          <h2 className="text-balance text-5xl font-medium leading-[1.1] tracking-[-0.05em]">
            Shop smarter.
            <span className="block font-extrabold text-brand-700">Sell better.</span>
          </h2>
          <ul className="mt-8 space-y-2.5">
            {highlights.map(({ icon, text }) => (
              <li key={icon} className="flex items-center gap-3 rounded-full border border-white bg-white/80 p-1.5 pr-4 text-sm font-semibold">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand-100 text-brand-800">
                  <Icon name={icon} size={17} />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </aside>
        <div className="landing-entrance mx-auto w-full max-w-md">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
