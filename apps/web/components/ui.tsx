"use client";
import { useCallback, useEffect, useState } from "react";
import type { LucideIcon } from "lucide-react";
import { api, companyId } from "@/lib/api";

export function useCompany() {
  const [cid, setCid] = useState<string | null>(null);
  useEffect(() => { const t = setInterval(() => { const c = companyId(); if (c) { setCid(c); clearInterval(t); } }, 100); const c = companyId(); if (c) setCid(c); return () => clearInterval(t); }, []);
  return cid;
}

export function useApi<T>(path: string | null, every?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    if (!path) return;
    api<T>(path).then((d) => { setData(d); setError(null); }).catch((e) => setError(String(e.message ?? e)));
  }, [path]);
  useEffect(() => { load(); if (!every) return; const t = setInterval(load, every); return () => clearInterval(t); }, [load, every]);
  return { data, error, reload: load };
}

export function Card({ title, children, right, icon: Icon }: { title?: string; children: React.ReactNode; right?: React.ReactNode; icon?: LucideIcon }) {
  return (
    <section className="depth-card rounded-2xl border border-line bg-white/80 p-5 backdrop-blur-md">
      {(title || right) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="flex items-center gap-2.5 font-display text-base font-semibold text-paper">
            {Icon && <span className="grid size-8 place-items-center rounded-lg border border-line bg-ink-3 text-accent"><Icon size={17} strokeWidth={1.7} /></span>}
            {title}
          </h2>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

const TONE: Record<string, string> = {
  escalate: "bg-amber-50 text-amber-800 ring-amber-200", escalated: "bg-amber-50 text-amber-800 ring-amber-200",
  block: "bg-red-50 text-red-700 ring-red-200", blocked: "bg-red-50 text-red-700 ring-red-200",
  approve: "bg-teal-50 text-teal-800 ring-teal-200", posted: "bg-teal-50 text-teal-800 ring-teal-200",
  done: "bg-teal-50 text-teal-800 ring-teal-200", admitted: "bg-teal-50 text-teal-800 ring-teal-200",
  rejected: "bg-red-50 text-red-700 ring-red-200", degraded: "bg-red-50 text-red-700 ring-red-200",
  running: "bg-blue-50 text-blue-700 ring-blue-200", started: "bg-blue-50 text-blue-700 ring-blue-200", retrying: "bg-amber-50 text-amber-800 ring-amber-200",
  pending: "bg-slate-100 text-slate-600 ring-slate-200", not_run: "bg-slate-100 text-slate-600 ring-slate-200",
};
export function Badge({ children }: { children: string }) {
  return <span className={`inline-flex items-center rounded-lg px-2 py-0.5 font-sub text-xs font-medium ring-1 ring-inset ${TONE[children] ?? "bg-slate-100 text-slate-700 ring-slate-200"}`}>{children}</span>;
}

export function Err({ error }: { error: string | null }) {
  return error ? <div className="rounded-xl border border-red-200 bg-red-50/90 p-3.5 font-sub text-sm text-red-800">{error}</div> : null;
}

export function Page({ title, subtitle, icon: Icon, children }: { title: string; subtitle?: string; icon?: LucideIcon; children: React.ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-7xl flex-1 space-y-5 px-5 pb-16 pt-40">
      <header className="flex items-center gap-4">
        {Icon && <span className="grid size-12 place-items-center rounded-2xl border border-line bg-white/80 text-accent shadow-sm backdrop-blur"><Icon size={24} strokeWidth={1.6} /></span>}
        <div>
          <h1 className="font-hero text-4xl leading-none text-paper sm:text-5xl">{title}</h1>
          {subtitle && <p className="mt-2 font-sub text-muted">{subtitle}</p>}
        </div>
      </header>
      {children}
    </main>
  );
}

export const pct = (x?: { k: number; n: number; rate: number | null; ci95: (number | null)[] } | null) =>
  !x || x.rate === null ? "n/a" : `${x.k}/${x.n} = ${(x.rate * 100).toFixed(1)}% (95% CI ${((x.ci95[0] ?? 0) * 100).toFixed(1)}–${((x.ci95[1] ?? 0) * 100).toFixed(1)}%)`;
