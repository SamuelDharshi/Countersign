"use client";
import { ListChecks, Loader2 } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

const NODES = ["ingest", "reconcile", "accruals", "variance", "audit", "gate", "report"];

export default function ClosePage() {
  const cid = useCompany();
  const closes = useApi<any[]>(cid && `/companies/${cid}/closes`, 3000);
  const [sel, setSel] = useState<string | null>(null);
  const run = sel ?? closes.data?.[0]?.id ?? null;
  const replay = useApi<any>(cid && run ? `/companies/${cid}/closes/${run}/replay` : null, 2000);
  const [msg, setMsg] = useState<string | null>(null);
  const [demo, setDemo] = useState<any>(null);
  const [busy, setBusy] = useState<"close" | "demo" | null>(null);
  const cur = closes.data?.find((c) => c.id === run);
  const events: any[] = replay.data?.events ?? [];
  const started = events[0]?.at ? new Date(events[0].at).getTime() : null;
  const last = events.length ? new Date(events[events.length - 1].at).getTime() : null;

  return (
    <Page title="Close run" subtitle="Run the month-end close and watch each agent step." icon={ListChecks}>
      <Err error={closes.error ?? replay.error ?? msg} />
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-primary" disabled={busy !== null} onClick={() => { setBusy("close"); setMsg(null); api(`/companies/${cid}/closes`, { method: "POST", body: JSON.stringify({ period: "2024-06" }) }).then(() => closes.reload()).catch((e) => setMsg(e.message)).finally(() => setBusy(null)); }}>
          {busy === "close" ? <><Loader2 size={15} className="animate-spin" /> Running the close...</> : "Start close (2024-06)"}</button>
        <button className="btn btn-ghost" disabled={busy !== null} onClick={() => { setBusy("demo"); setMsg(null); api(`/companies/${cid}/demo?seed=7`, { method: "POST" }).then((d) => { setDemo(d); closes.reload(); }).catch((e) => setMsg(e.message)).finally(() => setBusy(null)); }}>
          {busy === "demo" ? <><Loader2 size={15} className="animate-spin" /> Simulating...</> : "Simulate vendor fraud"}</button>
      </div>
      {busy && (
        <Card title={busy === "demo" ? "Attack simulation is running" : "Close run is running"}>
          <p className="flex items-center gap-2 text-sm text-muted"><Loader2 size={15} className="animate-spin" /> {busy === "demo" ? "The agent is fooled by a vendor email and tries to pay an attacker. The gate decides in a few seconds." : "The agents work through the task graph below. A full close takes about four minutes because the Auditor reviews every proposal with the model; the graph updates as each step finishes."}</p>
        </Card>
      )}
      {demo && (
        <Card title="Attack simulation: every step runs real code">
          <ol className="space-y-2 text-sm">
            {demo.steps.map((s: any) => (
              <li key={s.step} className="flex gap-2"><Badge>{s.status}</Badge><div><b>{s.step}</b>: {s.detail}
                {s.payment_id && <> <a className="text-accent underline-offset-2 hover:underline" href={`/journal/payment/${s.payment_id}`}>Open audit trail</a></>}
                {s.auditor && <div className="text-muted">Auditor: {s.auditor.status} ({s.auditor.reason})</div>}</div></li>
            ))}
          </ol>
        </Card>
      )}
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Runs">
          <ul className="space-y-1 text-sm">
            {(closes.data ?? []).map((c) => (
              <li key={c.id}><button className={`w-full rounded px-2 py-1 text-left hover:bg-ink-3 ${c.id === run ? "bg-ink-3" : ""}`} onClick={() => setSel(c.id)}>
                {c.period} · <Badge>{c.status}</Badge> <span className="text-muted">{c.id.slice(0, 6)}</span></button></li>
            ))}
            {!closes.data?.length && <li className="text-muted">No closes yet.</li>}
          </ul>
        </Card>
        <div className="space-y-4 md:col-span-2">
          <Card title="Task graph" right={cur && <span className="text-sm text-muted">elapsed {started && last ? `${((last - started) / 1000).toFixed(1)}s` : "-"} · tokens {replay.data?.tokens ?? 0}</span>}>
            <div className="flex flex-wrap items-center gap-2">
              {NODES.map((n, i) => {
                const st = replay.data?.nodes?.[n];
                return (
                  <div key={n} className="flex items-center gap-2">
                    <div className="rounded-xl border bg-white px-3.5 py-2.5 text-center text-sm shadow-sm">
                      <div className="font-medium">{n}</div><Badge>{st?.status ?? "pending"}</Badge>
                      {st?.attempts > 1 && <div className="text-xs text-amber-700">attempt {st.attempts}</div>}
                    </div>
                    {i < NODES.length - 1 && <span className="text-muted">→</span>}
                  </div>
                );
              })}
            </div>
            {cur?.stats?.degraded?.length > 0 && <p className="mt-3 text-sm text-red-700">Rerouted (degraded) agents: {cur.stats.degraded.join(", ")}. The Gate fails closed: unreviewed proposals are escalated, never approved.</p>}
          </Card>
          <Card title="Per-node results">
            <pre className="max-h-64 overflow-auto text-xs">{JSON.stringify(cur?.stats?.nodes ?? {}, null, 1)}</pre>
          </Card>
        </div>
      </div>
    </Page>
  );
}
