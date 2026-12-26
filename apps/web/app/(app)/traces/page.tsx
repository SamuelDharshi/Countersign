"use client";
import { GitBranch } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { Badge, Card, Err, Page, useApi, useCompany } from "@/components/ui";

export default function Traces() {
  const cid = useCompany();
  const closes = useApi<any[]>(cid && `/companies/${cid}/traces`);
  const [run, setRun] = useState<string | null>(null);
  const [upto, setUpto] = useState<number | null>(null);
  const sel = run ?? closes.data?.[0]?.id ?? null;
  const r = useApi<any>(cid && sel ? `/companies/${cid}/closes/${sel}/replay${upto ? `?upto=${upto}` : ""}` : null);
  const [msg, setMsg] = useState<string | null>(null);
  const n = r.data?.events.length ?? 0;
  return (
    <Page title="Traces" subtitle="Replay any close, or fork it from any step." icon={GitBranch}>
      <Err error={closes.error ?? r.error ?? msg} />
      <select className="input !w-auto" value={sel ?? ""} onChange={(e) => { setRun(e.target.value); setUpto(null); }}>{closes.data?.map((c) => <option key={c.id} value={c.id}>{c.period} · {c.status} · {c.id.slice(0, 6)}</option>)}</select>
      {r.data && (<>
        <Card title="Replay (reconstructed from the append-only log; no model is called)" right={<span className="text-sm text-muted">tokens {r.data.tokens} · cost {r.data.cost_usd ?? "n/a (no priced calls)"}</span>}>
          <input type="range" min={1} max={Math.max(n, 1)} value={upto ?? n} className="w-full" onChange={(e) => setUpto(Number(e.target.value))} />
          <div className="mb-2 text-sm">Showing events up to #{upto ?? n}. {Object.entries(r.data.nodes).map(([k, v]: any) => <span key={k} className="mr-2">{k}:<Badge>{v.status}</Badge></span>)}</div>
          <button className="btn btn-ghost !py-1.5" onClick={() => api(`/companies/${cid}/closes/${sel}/fork?from_seq=${upto ?? n}`, { method: "POST" }).then((x) => setMsg(`Forked to new run ${x.new_run_id}; kept ${x.kept_nodes.join(", ")}; re-running the rest.`)).catch((e) => setMsg(e.message))}>Fork from here</button>
        </Card>
        <Card title="Events"><table className="w-full text-xs"><tbody>{r.data.events.map((e: any) => <tr key={e.seq} className="border-t align-top"><td className="py-1 pr-2">{e.seq}</td><td className="pr-2">{e.kind}</td><td className="pr-2">{e.actor}</td><td><code className="break-all">{JSON.stringify(e.payload).slice(0, 300)}</code></td></tr>)}</tbody></table></Card>
      </>)}
    </Page>
  );
}
