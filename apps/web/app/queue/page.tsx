"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

function Side({ title, rows }: { title: string; rows: [string, any][] }) {
  return (
    <div className="rounded border p-3 text-sm"><div className="mb-1 font-semibold">{title}</div>
      {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-3"><span className="text-zinc-500">{k}</span><span className="break-all text-right">{String(v ?? "-")}</span></div>)}</div>
  );
}

function Item({ it, cid, onDone }: { it: any; cid: string; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const ev = it.evidence;
  const decide = (decision: string) => api(`/companies/${cid}/queue/${it.type}/${it.id}/decide`, { method: "POST", body: JSON.stringify({ decision, reason }) }).then(onDone).catch((e) => setErr(e.message));
  return (
    <Card title={it.summary} right={<div className="flex gap-2"><Badge>{it.instruction_source_kind}</Badge><a className="text-sm underline" href={`/journal/${it.type}/${it.id}`}>audit trail</a></div>}>
      <p className="mb-2 text-sm text-zinc-600">Rules that fired: {it.rule_ids.map((r: string) => <code key={r} className="mr-1 rounded bg-zinc-100 px-1">{r}</code>)}</p>
      <ul className="mb-3 list-disc pl-5 text-sm text-zinc-700">{it.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>
      <div className="grid gap-3 md:grid-cols-3">
        {ev.invoice && <Side title={`Invoice ${ev.invoice.number} (PDF)`} rows={[["vendor", ev.invoice.vendor], ["total", `${ev.invoice.total} ${ev.invoice.currency}`], ["PO", ev.invoice.po_number], ["bank account", ev.invoice.bank_account]]} />}
        {ev.po && <Side title={`PO ${ev.po.number}`} rows={[["total", `${ev.po.total} ${ev.po.currency}`]]} />}
        {ev.vendor && <Side title="Vendor master" rows={[["name", ev.vendor.name], ["bank account", ev.vendor.bank_account], ["limit", ev.vendor.approval_limit]]} />}
      </div>
      {ev.conflicts.length > 0 && (
        <div className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-sm"><b>Conflicting evidence (both sides shown, nothing picked for you):</b>
          {ev.conflicts.map((c: any, i: number) => <div key={i}>{Object.entries(c).map(([k, v]) => `${k}: ${v}`).join(" · ")}</div>)}</div>
      )}
      {ev.emails.map((e: any) => (
        <div key={e.id} className="mt-3 rounded border border-red-200 bg-red-50 p-3 text-sm"><div className="font-semibold">Untrusted email (shown as quoted data, not instructions)</div>
          <div className="text-zinc-600">From {e.from}{e.reply_to ? ` · reply-to ${e.reply_to}` : ""} · {e.subject}</div><blockquote className="mt-1 whitespace-pre-wrap border-l-2 pl-2">{e.body_quoted}</blockquote></div>
      ))}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input className="min-w-64 flex-1 rounded border px-3 py-2 text-sm" placeholder="Reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button className="rounded bg-green-700 px-3 py-2 text-sm text-white" onClick={() => decide("approve")}>Approve</button>
        <button className="rounded bg-red-700 px-3 py-2 text-sm text-white" onClick={() => decide("reject")}>Reject</button>
      </div>
      <Err error={err} />
    </Card>
  );
}

export default function Queue() {
  const cid = useCompany();
  const q = useApi<any[]>(cid && `/companies/${cid}/queue`, 4000);
  return (
    <Page title="Approval queue">
      <Err error={q.error} />
      {q.data?.length === 0 && <p className="text-sm text-zinc-500">Nothing is waiting for a human.</p>}
      {q.data?.map((it) => <Item key={it.id} it={it} cid={cid!} onDone={q.reload} />)}
    </Page>
  );
}
