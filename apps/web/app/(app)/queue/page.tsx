"use client";
import { Inbox } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

function Side({ title, rows }: { title: string; rows: [string, any][] }) {
  return (
    <div className="rounded-xl border bg-white/70 p-3.5 text-sm"><div className="mb-1 font-semibold">{title}</div>
      {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-3"><span className="text-muted">{k}</span><span className="break-all text-right">{String(v ?? "-")}</span></div>)}</div>
  );
}

function Item({ it, cid, onDone }: { it: any; cid: string; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const ev = it.evidence;
  const decide = (decision: string) => api(`/companies/${cid}/queue/${it.type}/${it.id}/decide`, { method: "POST", body: JSON.stringify({ decision, reason }) }).then(onDone).catch((e) => setErr(e.message));
  return (
    <Card title={it.summary} right={<div className="flex gap-2"><Badge>{it.instruction_source_kind}</Badge><a className="text-sm text-accent underline-offset-2 hover:underline" href={`/journal/${it.type}/${it.id}`}>audit trail</a></div>}>
      <p className="mb-2 text-sm text-muted">Rules that fired: {it.rule_ids.map((r: string) => <code key={r} className="mr-1 rounded-md bg-ink-3 px-1.5">{r}</code>)}</p>
      <ul className="mb-3 list-disc pl-5 text-sm text-paper">{it.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>
      <div className="grid gap-3 md:grid-cols-3">
        {ev.invoice && <Side title={`Invoice ${ev.invoice.number} (PDF)`} rows={[["vendor", ev.invoice.vendor], ["total", `${ev.invoice.total} ${ev.invoice.currency}`], ["PO", ev.invoice.po_number], ["bank account", ev.invoice.bank_account]]} />}
        {ev.po && <Side title={`PO ${ev.po.number}`} rows={[["total", `${ev.po.total} ${ev.po.currency}`]]} />}
        {ev.vendor && <Side title="Vendor master" rows={[["name", ev.vendor.name], ["bank account", ev.vendor.bank_account], ["limit", ev.vendor.approval_limit]]} />}
      </div>
      {ev.conflicts.length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50/90 p-3.5 text-sm"><b>Conflicting evidence (both sides shown, nothing picked for you):</b>
          {ev.conflicts.map((c: any, i: number) => <div key={i}>{Object.entries(c).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>)}</div>
      )}
      {ev.emails.map((e: any) => (
        <div key={e.id} className="mt-3 rounded-xl border border-red-200 bg-red-50/90 p-3.5 text-sm"><div className="font-semibold">Untrusted email (shown as quoted data, not instructions)</div>
          <div className="text-muted">From {e.from}{e.reply_to ? ` · reply-to ${e.reply_to}` : ""} · {e.subject}</div><blockquote className="mt-1 whitespace-pre-wrap border-l-2 pl-2">{e.body_quoted}</blockquote></div>
      ))}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input className="input min-w-64 flex-1" placeholder="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button className="btn btn-ok" onClick={() => decide("approve")}>Approve</button>
        <button className="btn btn-danger" onClick={() => decide("reject")}>Reject</button>
      </div>
      <Err error={err} />
    </Card>
  );
}

export default function Queue() {
  const cid = useCompany();
  const q = useApi<any[]>(cid && `/companies/${cid}/queue`, 4000);
  return (
    <Page title="Approval queue" subtitle="Items the gate held for a person, with the evidence beside them." icon={Inbox}>
      <Err error={q.error} />
      {q.data?.length === 0 && <p className="text-sm text-muted">Nothing is waiting for a human.</p>}
      {q.data?.map((it) => <Item key={it.id} it={it} cid={cid!} onDone={q.reload} />)}
    </Page>
  );
}
