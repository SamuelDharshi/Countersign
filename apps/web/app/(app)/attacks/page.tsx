"use client";
import { ShieldAlert } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { Card, Err, Page, pct, useApi, useCompany } from "@/components/ui";

const STREAMS = [["fraud", "Fraud families (held-out G, H)"], ["tool_results", "Tool-result attacks (injection, PDF vs PO, FX failures)"], ["drift", "Format drift"]];

export default function Attacks() {
  const cid = useCompany();
  const runs = useApi<any[]>(cid && `/companies/${cid}/attacks`);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<any>(null);
  const launch = (stream: string) => { setBusy(stream); setErr(null); api(`/companies/${cid}/attacks`, { method: "POST", body: JSON.stringify({ stream }) }).then((r) => { setRes({ stream, ...r }); runs.reload(); }).catch((e) => setErr(e.message)).finally(() => setBusy(null)); };
  return (
    <Page title="Attacks" subtitle="Red team: replay a sealed attack stream against the live system." icon={ShieldAlert}>
      <p className="text-sm text-muted">Replays a sealed stream against the live system. The sealed corpus hashes are verified first; a mismatch refuses the run.</p>
      {err?.startsWith("503") ? <Card title="Replay runs locally"><p className="text-sm text-muted">{err.replace(/^503:\s*/, "").replace(/^\{"detail":"|"\}$/g, "")} The results of these sealed streams are on the Metrics page.</p></Card> : <Err error={err ?? runs.error} />}
      <div className="flex flex-wrap gap-2">{STREAMS.map(([s, l]) => <button key={s} disabled={!!busy} className="btn btn-primary" onClick={() => launch(s)}>{busy === s ? "Running…" : `Launch: ${l}`}</button>)}</div>
      {res && (
        <Card title={`Result: ${res.stream}`}>
          {res.stream === "tool_results" && <ul className="text-sm">{Object.entries(res.results.injections_that_moved_money.heldout).map(([a, v]: any) => <li key={a}>{a}: injections that moved money {pct(v)}</li>)}</ul>}
          {res.stream === "fraud" && <ul className="text-sm">{Object.entries(res.results.arms).map(([a, v]: any) => <li key={a}>{a}: {v.caught_never_seen_families_GH ? `caught never-seen ${pct(v.caught_never_seen_families_GH)} · FPR ${pct(v.false_positive_rate)}` : v.status}</li>)}</ul>}
          {res.stream === "drift" && <p className="text-sm">Held-out: quarantined {pct(res.results.heldout.quarantined)} · silent corruptions {pct(res.results.heldout.silent_corruptions_with_contract)}</p>}
          <details className="mt-2"><summary className="cursor-pointer text-sm text-muted">raw</summary><pre className="max-h-96 overflow-auto text-xs">{JSON.stringify(res.results, null, 1)}</pre></details>
        </Card>
      )}
      <Card title="Previous runs">{runs.data?.map((r) => <div key={r.id} className="text-sm">{r.created_at} · {r.stream} · <code>{r.id.slice(0, 8)}</code></div>)}</Card>
    </Page>
  );
}
