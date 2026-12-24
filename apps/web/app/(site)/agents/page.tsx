"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Plus, Search } from "lucide-react";
import { motion } from "motion/react";
import AgentCard from "@/components/site/AgentCard";
import { type Agent, fetchAllAgents } from "@/lib/agents";

const TABS = [["all", "All"], ["builtin", "Built-in"], ["registered", "Registered"]] as const;
type Tab = (typeof TABS)[number][0];

export default function Marketplace() {
  const [agents, setAgents] = useState<Agent[] | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("all");
  const [q, setQ] = useState("");

  useEffect(() => {
    fetchAllAgents().then((r) => { setAgents(r.agents); setSignedIn(r.signedIn); }).catch((e) => setErr(e.message));
  }, []);

  const shown = useMemo(() => (agents ?? []).filter((a) =>
    (tab === "all" || (tab === "builtin" ? a.builtin : !a.builtin)) &&
    (a.name + " " + a.summary).toLowerCase().includes(q.trim().toLowerCase())), [agents, tab, q]);

  return (
    <div className="mx-auto min-h-screen max-w-7xl px-6 pb-24 pt-32">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="font-hero text-6xl text-paper sm:text-7xl">Agent marketplace</h1>
          <p className="mt-3 font-sub text-muted">Every agent proposes. None can write the ledger.</p>
        </div>
        <Link href="/agents/register" className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-3 font-sub font-medium text-ink transition-transform hover:-translate-y-0.5">
          <Plus size={18} /> Register an agent
        </Link>
      </div>

      <div className="mt-10 flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Filter agents" className="relative flex rounded-xl border border-line bg-ink-2 p-1">
          {TABS.map(([id, label]) => (
            <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
              className="relative rounded-lg px-4 py-2 font-sub text-sm text-muted transition-colors aria-selected:text-ink">
              {tab === id && <motion.span layoutId="tab-pill" className="absolute inset-0 rounded-lg bg-paper" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}
              <span className="relative">{label}</span>
            </button>
          ))}
        </div>
        <label className="relative">
          <span className="sr-only">Search agents</span>
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search"
            className="w-56 rounded-xl border border-line bg-ink-2 py-2.5 pl-9 pr-3 font-sub text-sm text-paper placeholder:text-muted" />
        </label>
      </div>

      {err && <p role="alert" className="mt-10 rounded-xl border border-danger/40 bg-danger/10 p-4 font-sub text-danger">{err}</p>}
      {!agents && !err && <p className="mt-10 font-sub text-muted">Loading…</p>}
      {agents && (
        <div key={tab + q} className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {shown.map((a, i) => <AgentCard key={a.id} agent={a} index={i} />)}
        </div>
      )}
      {agents && shown.length === 0 && (
        <p className="mt-10 font-sub text-muted">
          {tab === "registered" && !signedIn ? <>Sign in to see agents registered in your workspace. <Link href="/login" className="text-accent underline">Sign in</Link></> : "No agents match."}
        </p>
      )}
    </div>
  );
}
