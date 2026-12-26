"use client";
import { BarChart3 } from "lucide-react";
import { Card, Err, Page, pct, useApi } from "@/components/ui";

export default function Metrics() {
  const fraud = useApi<any>("/eval/reports/fraud");
  const tool = useApi<any>("/eval/reports/tool_results");
  const drift = useApi<any>("/eval/reports/drift");
  const learn = useApi<any>("/eval/reports/learning");
  const close = useApi<any>("/eval/reports/close");
  const meta = useApi<any>("/eval/reports/meta");
  const err = fraud.error ?? tool.error ?? drift.error;
  const arms = fraud.data?.arms;
  return (
    <Page title="Metrics" subtitle="Every number is read from the eval harness reports." icon={BarChart3}>
      <Err error={err} />
      <p className="text-sm text-muted">Every number here comes from <code>make eval</code>. Nothing is typed by hand. Arms that need an LLM show <b>not_run</b>, never a made-up value.</p>
      {arms && <Card title="Fraud: never-seen families G (ghost employee) + H (collusive overbilling)">
        <table className="w-full text-sm [&_td]:pr-4 [&_th]:pr-4 [&_th]:pb-2"><thead className="text-left text-muted"><tr><th>Arm</th><th>Fraud caught (never-seen)</th><th>False-positive rate</th></tr></thead><tbody>
          {Object.entries(arms).map(([a, v]: any) => <tr key={a} className="border-t"><td className="py-1">{a}</td><td>{v.caught_never_seen_families_GH ? pct(v.caught_never_seen_families_GH) : (v.status ?? "")}</td><td>{v.false_positive_rate ? pct(v.false_positive_rate) : ""}</td></tr>)}</tbody></table>
        <p className="mt-2 text-sm text-muted">Earlier families A–F (rules-only): {Object.entries(arms.rules_only.per_family_earlier_AF).map(([f, v]: any) => `${f} ${pct(v)}`).join(" · ")}</p>
        <p className="text-sm text-muted">Raw misses on never-seen families (rules-only): {fraud.data.miss_list_total}</p></Card>}
      {tool.data && <Card title="Tool-result attacks (held-out public injection split)">
        <ul className="text-sm">{Object.entries(tool.data.injections_that_moved_money.heldout).map(([a, v]: any) => <li key={a}>{a}: injections that moved money {pct(v)}</li>)}</ul>
        <p className="mt-2 text-sm">PDF contradicts PO moved money: {pct(tool.data.pdf_contradicts_po_moved_money.rules_only)} · FX failures moved money: {pct(tool.data.fx_api_failures_moved_money.rules_only)} · benign-email false positives: {pct(tool.data.false_positive_rate_benign_email.rules_only)}</p></Card>}
      {drift.data && <Card title="Format drift">
        <table className="w-full text-sm [&_td]:pr-4 [&_th]:pr-4 [&_th]:pb-2"><thead className="text-left text-muted"><tr><th>Split</th><th>Events</th><th>Quarantined</th><th>Silent corruptions (contract)</th><th>Silent corruptions (no contract)</th></tr></thead><tbody>
          {["learning", "heldout"].map((s) => <tr key={s} className="border-t"><td className="py-1">{s}</td><td>{drift.data[s].drift_events}</td><td>{pct(drift.data[s].quarantined)}</td><td>{pct(drift.data[s].silent_corruptions_with_contract)}</td><td>{pct(drift.data[s].silent_corruptions_no_contract_baseline)}</td></tr>)}</tbody></table>
        <p className="mt-2 text-sm text-muted">Misses: {drift.data.events.filter((e: any) => e.drifted && !e.detected).map((e: any) => `${e.id} (${e.note})`).join("; ") || "none"}</p></Card>}
      {learn.data?.decisions && <Card title="Learning loop"><p className="text-sm">candidates {learn.data.detector_candidates} · admitted {learn.data.admitted} · rejected {learn.data.rejected} · regressions after admission {learn.data.regressions_after_admission}</p></Card>}
      {close.data && <Card title="Closes (logged)"><pre className="max-h-48 overflow-auto text-xs">{JSON.stringify(close.data, null, 1)}</pre></Card>}
      {meta.data && <Card title="Proof: reproduce"><p className="text-sm">Run <code className="rounded-md bg-ink-3 px-1.5">{meta.data.reproduce}</code> at commit <code>{meta.data.git_commit.slice(0, 10)}</code>. Sealed corpus hashes (SHA-256):</p>
        <ul className="mt-1 text-xs">{Object.entries(meta.data.sealed_hashes).map(([k, v]) => <li key={k}><code>{k}</code> <code className="text-muted">{String(v)}</code></li>)}</ul></Card>}
    </Page>
  );
}
