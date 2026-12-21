"use client";
import Link from "next/link";
import { token } from "@/lib/api";
import { Badge, Err, Page, useApi, useCompany } from "@/components/ui";

async function download(cid: string, path: string, name: string) {
  const r = await fetch(`/api/companies/${cid}/${path}`, { headers: { Authorization: `Bearer ${token()}` } });
  if (!r.ok) { alert(`${r.status}: ${(await r.json().catch(() => ({}))).detail ?? r.statusText}`); return; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob());
  a.download = name;
  a.click();
}

export default function Journal() {
  const cid = useCompany();
  const e = useApi<any[]>(cid && `/companies/${cid}/entries`, 5000);
  return (
    <Page title="Journal & payments (click a row for the full audit trail)">
      <Err error={e.error} />
      <div className="flex flex-wrap gap-2 text-sm">{[["trial_balance", "Trial balance"], ["variance", "Variance commentary"], ["exceptions", "Exceptions log"]].flatMap(([k, l]) => ["csv", "pdf"].map((f) => <button key={k + f} className="rounded border bg-white px-3 py-1 hover:bg-zinc-100" onClick={() => download(cid!, `reports/${k}.${f}`, `${k}.${f}`)}>{l} .{f}</button>))}<button className="rounded border bg-white px-3 py-1 hover:bg-zinc-100" onClick={() => download(cid!, "connectors/xero_manual_journal_csv/export", "journals.csv")}>Export to Xero (manual journal CSV)</button></div>
      <table className="w-full rounded-lg border bg-white text-sm"><thead className="bg-zinc-50 text-left text-zinc-500"><tr><th className="p-2">Type</th><th>Summary</th><th>Status</th><th>Origin</th><th>Rules</th></tr></thead>
        <tbody>{e.data?.map((r) => (
          <tr key={r.id} className="border-t hover:bg-zinc-50"><td className="p-2">{r.type}</td><td><Link className="underline" href={`/journal/${r.type}/${r.id}`}>{r.summary}</Link></td>
            <td><Badge>{r.status}</Badge></td><td>{r.source_kind}</td><td>{r.rule_ids.join(", ")}</td></tr>))}</tbody></table>
    </Page>
  );
}
