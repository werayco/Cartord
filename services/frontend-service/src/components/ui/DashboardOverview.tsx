import type { ReactNode } from "react";
import { Skeleton } from "./feedback";

export const overviewPanel = "min-w-0 rounded-2xl border border-ink/5 bg-surface p-4";

export function DashboardOverview({ title, action, children }: {
  title: string;
  action: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-[100rem] space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3 pb-1">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
        {action}
      </header>
      {children}
    </div>
  );
}

export function OverviewMetric({ label, value, note, loading }: {
  label: string;
  value: ReactNode;
  note?: string;
  loading?: boolean;
}) {
  return (
    <section className={overviewPanel}>
      <h2 className="text-sm font-medium text-ink/65">{label}</h2>
      <div className="mt-3 break-words text-xl font-semibold tracking-tight 2xl:text-2xl">
        {loading ? <Skeleton className="h-7 w-20 max-w-full" /> : value}
      </div>
      {note && <p className="mt-1 text-xs text-ink/60">{note}</p>}
    </section>
  );
}
