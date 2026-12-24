"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2, Lock } from "lucide-react";
import { type Agent, type Catalog, fetchCatalog, registerAgent } from "@/lib/agents";
import { token } from "@/lib/api";

const STEPS = ["Identity", "Capabilities", "Review"] as const;

export default function Register() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [summary, setSummary] = useState("");
  const [proposes, setProposes] = useState<string[]>([]);
  const [tools, setTools] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<Agent | null>(null);

  useEffect(() => { setSignedIn(!!token()); fetchCatalog().then(setCatalog).catch((e) => setErr(e.message)); }, []);
  const toggle = (list: string[], set: (v: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const idOk = name.trim().length >= 2 && summary.trim().length >= 1;

  async function submit() {
    setBusy(true); setErr(null);
    try { setDone(await registerAgent({ name: name.trim(), summary: summary.trim(), proposes, tools })); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  const shell = "mx-auto min-h-screen max-w-2xl px-6 pb-24 pt-32";
  if (signedIn === false) return (
    <div className={shell}>
      <h1 className="font-hero text-5xl text-paper">Register an agent</h1>
      <p className="mt-4 font-sub text-muted">Sign in to register an agent in your workspace.</p>
      <Link href="/login" className="mt-8 inline-block rounded-xl bg-accent px-6 py-3 font-sub font-medium text-ink">Sign in</Link>
    </div>
  );
  if (done) return (
    <div className={shell}>
      <CheckCircle2 className="text-accent-2" size={40} />
      <h1 className="mt-4 font-hero text-5xl text-paper">{done.name} is registered</h1>
      <p className="mt-3 font-sub text-muted">Agent ID <span className="font-num text-paper">{done.id}</span>. It can propose. The gate still decides.</p>
      <Link href="/agents" className="mt-8 inline-block rounded-xl bg-paper px-6 py-3 font-sub font-medium text-ink">See it in the marketplace</Link>
    </div>
  );

  return (
    <div className={shell}>
      <h1 className="font-hero text-5xl text-paper sm:text-6xl">Register an agent</h1>
      <ol className="mt-8 flex gap-2" aria-label="Progress">
        {STEPS.map((s, i) => (
          <li key={s} aria-current={i === step} className={`flex-1 rounded-lg border px-3 py-2 font-sub text-sm ${i === step ? "border-accent text-paper" : i < step ? "border-line text-accent-2" : "border-line text-muted"}`}>
            <span className="font-num">{i + 1}</span> {s}
          </li>
        ))}
      </ol>

      <div className="mt-8 rounded-2xl border border-line bg-ink-2 p-6">
        {step === 0 && (
          <div className="space-y-5">
            <label className="block font-sub text-sm text-muted">Name
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="off"
                className="mt-1.5 w-full rounded-xl border border-line bg-ink-3 px-3.5 py-3 text-paper" />
            </label>
            <label className="block font-sub text-sm text-muted">What it does
              <textarea value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={300} rows={3}
                className="mt-1.5 w-full rounded-xl border border-line bg-ink-3 px-3.5 py-3 text-paper" />
              <span className="mt-1 block text-right font-num text-xs">{summary.length}/300</span>
            </label>
          </div>
        )}
        {step === 1 && catalog && (
          <div className="space-y-6">
            <fieldset><legend className="font-sub text-sm text-muted">It may propose</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {catalog.proposal_kinds.map((k) => <Chip key={k} on={proposes.includes(k)} onClick={() => toggle(proposes, setProposes, k)}>{k.replaceAll("_", " ")}</Chip>)}
              </div>
            </fieldset>
            <fieldset><legend className="font-sub text-sm text-muted">Read-only tools it may use</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {catalog.tools.map((t) => <Chip key={t} on={tools.includes(t)} onClick={() => toggle(tools, setTools, t)}>{t}</Chip>)}
              </div>
            </fieldset>
          </div>
        )}
        {step === 2 && (
          <div className="space-y-3 font-sub text-paper">
            <p><span className="text-muted">Name </span>{name}</p>
            <p><span className="text-muted">Does </span>{summary}</p>
            <p><span className="text-muted">Proposes </span>{proposes.length ? proposes.join(", ").replaceAll("_", " ") : "nothing"}</p>
            <p><span className="text-muted">Tools </span><span className="font-num">{tools.length}</span> read-only</p>
            <p className="flex items-center gap-2 pt-2 text-sm text-muted"><Lock size={14} />No ledger access is granted. Proposals go to the gate.</p>
          </div>
        )}
        {err && <p role="alert" className="mt-5 font-sub text-sm text-danger">{err}</p>}
      </div>

      <div className="mt-6 flex justify-between">
        <button disabled={step === 0} onClick={() => setStep(step - 1)} className="rounded-xl border border-line px-5 py-3 font-sub text-paper disabled:opacity-30">Back</button>
        {step < 2
          ? <button disabled={step === 0 && !idOk} onClick={() => setStep(step + 1)} className="rounded-xl bg-paper px-6 py-3 font-sub font-medium text-ink disabled:opacity-40">Next</button>
          : <button disabled={busy} onClick={submit} className="rounded-xl bg-accent px-6 py-3 font-sub font-medium text-ink disabled:opacity-40">{busy ? "Registering…" : "Register"}</button>}
      </div>
    </div>
  );
}

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick}
      className={`rounded-lg border px-3 py-2 font-sub text-sm transition-colors ${on ? "border-accent bg-accent/15 text-accent" : "border-line text-muted hover:border-paper/40 hover:text-paper"}`}>
      {children}
    </button>
  );
}
