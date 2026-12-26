"use client";
import { GraduationCap } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

export default function Learning() {
  const cid = useCompany();
  const l = useApi<any>(cid && `/companies/${cid}/learning`, 8000);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Page title="Learning" subtitle="Model and skill versions, and who was admitted." icon={GraduationCap}>
      <Err error={err ?? l.error} />
      <div className="flex items-center gap-3"><button disabled={busy} className="btn btn-primary" onClick={() => { setBusy(true); setErr(null); api(`/companies/${cid}/learning/run`, { method: "POST" }).then(l.reload).catch((e) => setErr(e.message)).finally(() => setBusy(false)); }}>{busy ? "Training…" : "Run learning loop"}</button>
        <span className="text-sm text-muted">experience records: {l.data?.experience_records ?? "-"}. A candidate is admitted only if it beats the current system on the SEALED held-out set, stays within the false-positive budget, and regresses on no earlier family.</span></div>
      <Card title="Detector versions">
        {l.data?.model_versions.map((m: any) => (
          <div key={`${m.name}${m.version}`} className="border-b py-2 text-sm last:border-0"><b>{m.name} v{m.version}</b> <Badge>{m.status}</Badge>
            <ul className="ml-5 list-disc">{m.admission?.reasons?.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>
            <div className="text-xs text-muted">trained on {m.provenance?.n_train} cases ({m.provenance?.n_synthetic} synthetic) · artifact sha256 {m.provenance?.artifact_sha256?.slice(0, 16)} · sealed hashes verified</div></div>))}
        {!l.data?.model_versions.length && <p className="text-sm text-muted">No candidates yet.</p>}
      </Card>
      <Card title="Repair skills (format drift)">
        {l.data?.skills.map((s: any, i: number) => <div key={i} className="border-b py-2 text-sm last:border-0"><b>{s.source} v{s.version}</b> <Badge>{s.status}</Badge> proposed by {s.provenance?.proposed_by}<ul className="ml-5 list-disc">{s.admission?.reasons?.map((r: string, j: number) => <li key={j}>{r}</li>)}</ul></div>)}
        {!l.data?.skills.length && <p className="text-sm text-muted">No skills yet.</p>}
      </Card>
      <Card title="Quarantine">{l.data?.quarantine.map((q: any) => <div key={q.id} className="text-sm"><Badge>{q.status}</Badge> {q.source}: {q.reason}</div>)}{!l.data?.quarantine.length && <p className="text-sm text-muted">No quarantined feeds.</p>}</Card>
    </Page>
  );
}
