"use client";
import { FileSearch } from "lucide-react";
import { useParams } from "next/navigation";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

export default function Audit() {
  const { type, id } = useParams<{ type: string; id: string }>();
  const cid = useCompany();
  const a = useApi<any>(cid && `/companies/${cid}/audit/${type}/${id}`);
  const d = a.data;
  return (
    <Page title={`Audit trail: ${type} ${id.slice(0, 8)}`} subtitle="The gate verdict, the evidence and every human decision." icon={FileSearch}>
      <Err error={a.error} />
      {d && (<>
        <Card title="Outcome"><div className="flex flex-wrap items-center gap-3 text-sm"><Badge>{d.subject.status}</Badge> proposed by <b>{d.subject.proposed_by}</b> · instruction origin <Badge>{d.subject.instruction_source_kind}</Badge></div></Card>
        <Card title="Countersign Gate (deterministic, no LLM)"><div className="text-sm">Decision: <Badge>{d.gate?.decision}</Badge> rules: {d.gate?.rule_ids.map((r: string) => <code key={r} className="mx-1 rounded-md bg-ink-3 px-1.5">{r}</code>)}
          <ul className="mt-2 list-disc pl-5">{d.gate?.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul></div></Card>
        <Card title="Agent reasoning & Auditor findings"><p className="text-sm">{d.reasoning || "-"}</p><pre className="mt-2 overflow-auto text-xs">{JSON.stringify(d.auditor_findings, null, 1)}</pre></Card>
        <Card title="Source documents & evidence"><pre className="max-h-96 overflow-auto text-xs">{JSON.stringify(d.evidence, null, 1)}</pre>
          {[d.evidence.invoice?.document, d.evidence.po?.document, ...d.evidence.emails.map((e: any) => e.document)].filter(Boolean).map((doc: any) => (
            <div key={doc.id} className="mt-1 text-sm">{doc.source_kind}: {doc.filename} <code className="text-xs text-muted">sha256 {doc.sha256.slice(0, 12)}</code></div>))}</Card>
        <Card title="Model & tool calls (from the trace)"><pre className="max-h-96 overflow-auto text-xs">{JSON.stringify(d.tool_calls_and_model_calls, null, 1)}</pre></Card>
        <Card title="Human approvals">{d.approvals.length ? d.approvals.map((x: any, i: number) => <div key={i} className="text-sm"><b>{x.by}</b> ({x.role}) {x.decision}: {x.reason} <span className="text-muted">{x.at}</span></div>) : <span className="text-sm text-muted">none</span>}</Card>
      </>)}
    </Page>
  );
}
