"use client";
import { useCallback, useEffect, useState } from "react";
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

export function Card({ title, children, right }: { title?: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      {(title || right) && <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-semibold text-zinc-700">{title}</h2>{right}</div>}
      {children}
    </section>
  );
}

const TONE: Record<string, string> = {
  escalate: "bg-amber-100 text-amber-800", escalated: "bg-amber-100 text-amber-800", block: "bg-red-100 text-red-800", blocked: "bg-red-100 text-red-800",
  approve: "bg-green-100 text-green-800", posted: "bg-green-100 text-green-800", done: "bg-green-100 text-green-800", admitted: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800", degraded: "bg-red-100 text-red-800", running: "bg-blue-100 text-blue-800", retrying: "bg-amber-100 text-amber-800",
  pending: "bg-zinc-100 text-zinc-600", not_run: "bg-zinc-100 text-zinc-600",
};
export function Badge({ children }: { children: string }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${TONE[children] ?? "bg-zinc-100 text-zinc-700"}`}>{children}</span>;
}

export function Err({ error }: { error: string | null }) {
  return error ? <div className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div> : null;
}

export function Page({ title, children }: { title: string; children: React.ReactNode }) {
  return <main className="mx-auto w-full max-w-7xl flex-1 space-y-4 px-4 py-6"><h1 className="text-xl font-semibold tracking-tight">{title}</h1>{children}</main>;
}

export const pct = (x?: { k: number; n: number; rate: number | null; ci95: (number | null)[] } | null) =>
  !x || x.rate === null ? "n/a" : `${x.k}/${x.n} = ${(x.rate * 100).toFixed(1)}% (95% CI ${((x.ci95[0] ?? 0) * 100).toFixed(1)}–${((x.ci95[1] ?? 0) * 100).toFixed(1)}%)`;
