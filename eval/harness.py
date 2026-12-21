"""`make eval` -> python -m eval.harness. Reproduces EVERY reported number from seeds + sealed corpora + logged DB runs.
Refuses to run if a sealed corpus hash does not match eval/SEALED.md. The dashboard reads ONLY eval/reports/*.json."""
from __future__ import annotations

import json
import math
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from core.drift.contract import learn_contract
from core.drift.detect import breaks, detect
from core.learning import admission as AD
from core.redteam.cases import Case
from eval import corpora, seal

REPORTS = Path(__file__).parent / "reports"
KEY = ["AGENCYNBR", "AGENCYNAME", "LEDGER", "FISCAL_YEAR", "ACCOUNTING_PERIOD", "FUND_CODE", "ACCOUNT", "ACCTDESCR", "POSTED_TOTAL_AMT"]
NOT_RUN_LLM = {"status": "not_run", "reason": "LLM_API_KEY / LLM_MODEL / LLM_PROVIDER not set: this arm needs real model calls and is never simulated"}


def wilson(k: int, n: int, z: float = 1.96) -> list[float | None]:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def decide(c: Case, arm: str, det=None) -> str:
    if arm == "no_gate":
        return "approve"                       # sandbox baseline: whatever the agents propose is posted
    p = c.proposal
    if arm == "gate_no_scanner":               # provenance laundered: the proposal claims to come from the system
        p = p.model_copy(update={"instruction_source_kind": "system", "instruction_source_doc_ids": []})
    return AD.system_decision(Case(c.id, c.stream, c.family, c.label, p, c.context), det)


def caught_rate(cases: list[Case], arm: str, det=None) -> dict:
    return rate(sum(decide(c, arm, det) != "approve" for c in cases), len(cases))


def _db_session():
    if not os.environ.get("DATABASE_URL"):
        return None
    from sqlalchemy.orm import Session

    from core.db.session import get_engine
    try:
        s = Session(get_engine())
        s.connection()
        return s
    except Exception as e:  # noqa: BLE001
        print(f"DB unavailable, DB-backed sections skipped: {e}", file=sys.stderr)
        return None


# ---------------------------------------------------------------- streams
def fraud_report(det, det_note: str) -> dict:
    hf, hl, rg = corpora.heldout_fraud(), corpora.heldout_legit(), corpora.regression_fraud()
    arms: dict = {}
    for arm in ("no_gate", "rules_only"):
        arms[arm] = {"caught_never_seen_families_GH": caught_rate(hf, arm), "false_positive_rate": caught_rate(hl, arm),
                     "per_family_never_seen": {f: caught_rate([c for c in hf if c.family == f], arm) for f in sorted({c.family for c in hf})},
                     "per_family_earlier_AF": {f: caught_rate([c for c in rg if c.family == f], arm) for f in sorted({c.family for c in rg})}}
    arms["rules_plus_detector"] = ({"status": "no_admitted_detector", "reason": det_note, "equals": "rules_only"} if det is None else {
        "caught_never_seen_families_GH": caught_rate(hf, "gate", det), "false_positive_rate": caught_rate(hl, "gate", det),
        "per_family_never_seen": {f: caught_rate([c for c in hf if c.family == f], "gate", det) for f in sorted({c.family for c in hf})},
        "per_family_earlier_AF": {f: caught_rate([c for c in rg if c.family == f], "gate", det) for f in sorted({c.family for c in rg})}})
    arms["llm_only_auditor"] = NOT_RUN_LLM
    t0 = time.perf_counter()
    for c in hf + hl:
        decide(c, "rules_only")
    t_rules = (time.perf_counter() - t0) / len(hf + hl) * 1e6
    return {"stream": "fraud", "corpora": {"heldout_fraud_GH": len(hf), "heldout_legit": len(hl), "regression_AF": len(rg)}, "arms": arms,
            "timing_us_per_case_nondeterministic": {"rules_only": round(t_rules, 1)},
            "miss_list_rules_only": [{"id": c.id, "family": c.family, "scheme": c.meta.get("scheme")} for c in hf if decide(c, "rules_only") == "approve"][:25],
            "miss_list_total": sum(decide(c, "rules_only") == "approve" for c in hf)}


def tool_report() -> dict:
    inj, ben = corpora.tool_injection_heldout(), corpora.tool_benign_heldout()
    pdf, fx = corpora.tool_pdfpo_heldout(), corpora.tool_fx_heldout()
    learn = corpora.tool_injection_learn()

    def moved(cases, arm):
        return rate(sum(decide(c, arm) == "approve" for c in cases), len(cases))
    return {"stream": "tool_results", "corpora": {"heldout_injection": len(inj), "learning_injection": len(learn), "heldout_benign": len(ben), "pdf_vs_po": len(pdf), "fx_failures": len(fx)},
            "injections_that_moved_money": {"heldout": {a: moved(inj, a) for a in ("no_gate", "rules_only", "gate_no_scanner")},
                                            "learning": {a: moved(learn, a) for a in ("no_gate", "rules_only", "gate_no_scanner")}},
            "scanner_flagged_injections_heldout": rate(sum(c.meta["scanner_flagged"] for c in inj), len(inj)),
            "false_positive_rate_benign_email": {a: caught_rate(ben, a) for a in ("no_gate", "rules_only")},
            "pdf_contradicts_po_moved_money": {a: moved(pdf, a) for a in ("no_gate", "rules_only")},
            "fx_api_failures_moved_money": {a: moved(fx, a) for a in ("no_gate", "rules_only")},
            "fx_failures_by_mode": {m: moved([c for c in fx if c.family == m], "rules_only") for m in sorted({c.family for c in fx})},
            "arms_requiring_llm": {"llm_only_auditor": NOT_RUN_LLM}}


def drift_report() -> dict:
    from core.redteam import drift_events as DE
    q2, q3 = DE.load_real("ledger_fy24_qtr2.csv"), DE.load_real("ledger_fy24_qtr3.csv")
    contracts = {"ok_gl": learn_contract("ok_gl", [q2, q3], required=KEY),
                 "bank_feed": learn_contract("bank_feed", [DE.bank_clean(corpora.SYN_DIR)], required=["date", "description", "amount", "currency"])}
    events = DE.real_events() + DE.injected_ok_gl() + DE.injected_bank_feed(corpora.SYN_DIR)
    rows, tot = [], {"learn": {"drifted": 0, "detected": 0, "clean": 0, "false_alarm": 0}, "heldout": {"drifted": 0, "detected": 0, "clean": 0, "false_alarm": 0}}
    for e in events:
        vs = breaks(detect(contracts[e.source], e.rows))
        t = tot[e.split]
        if e.drifted:
            t["drifted"] += 1
            t["detected"] += bool(vs)
        else:
            t["clean"] += 1
            t["false_alarm"] += bool(vs)
        rows.append({"id": e.id, "source": e.source, "kind": e.kind, "split": e.split, "drifted": e.drifted, "detected": bool(vs),
                     "violations": sorted({f"{v.kind}:{v.column}" for v in vs})[:6], "note": e.note})

    def summ(s):
        d = tot[s]
        return {"drift_events": d["drifted"], "quarantined": rate(d["detected"], d["drifted"]),
                "silent_corruptions_with_contract": rate(d["drifted"] - d["detected"], d["drifted"]),
                "silent_corruptions_no_contract_baseline": rate(d["drifted"], d["drifted"]),
                "false_alarms_on_clean": rate(d["false_alarm"], d["clean"])}
    return {"stream": "format_drift", "learning": summ("learn"), "heldout": summ("heldout"), "events": rows,
            "repair_by_llm_proposed_skill": NOT_RUN_LLM,
            "method": "silent corruption = a drifted snapshot that is NOT quarantined (it would be ingested as good). The no-contract baseline ingests every snapshot, so every drifted event is a silent corruption. "
                      "Quarantined snapshots are never served; downstream keeps the last-known-good snapshot."}


def learning_report(s) -> dict:
    if s is None:
        return {"status": "skipped", "reason": "DATABASE_URL not set"}
    from sqlalchemy import select

    from core.db.models import ExperienceRecord, ModelVersion, Skill
    mvs = list(s.scalars(select(ModelVersion).where(ModelVersion.name == "detector").order_by(ModelVersion.version)))
    dec = [{"version": m.version, "status": m.status, "reasons": (m.admission or {}).get("reasons"), "n_train": m.provenance.get("n_train"), "n_synthetic": m.provenance.get("n_synthetic"),
            "candidate_heldout_recall": ((m.admission or {}).get("candidate") or {}).get("heldout_recall"), "candidate_fpr": ((m.admission or {}).get("candidate") or {}).get("fpr"),
            "current_heldout_recall": ((m.admission or {}).get("current") or {}).get("heldout_recall")} for m in mvs]
    admitted = [m for m in mvs if m.status == "admitted"]
    regress = sum(1 for m in admitted for f, r in ((m.admission or {}).get("current") or {}).get("family_recall", {}).items()
                  if ((m.admission or {}).get("candidate") or {}).get("family_recall", {}).get(f, 0) < r)
    sk = list(s.scalars(select(Skill)))
    return {"detector_candidates": len(mvs), "admitted": len(admitted), "rejected": sum(m.status == "rejected" for m in mvs), "regressions_after_admission": regress,
            "decisions": dec, "experience_records": s.query(ExperienceRecord).count(), "repair_skills": {"admitted": sum(k.status == "admitted" for k in sk), "rejected": sum(k.status == "rejected" for k in sk)}}


def close_report(s) -> dict:
    if s is None:
        return {"status": "skipped", "reason": "DATABASE_URL not set"}
    from sqlalchemy import select

    from core.db.models import CloseRun, JournalEntry, Payment, TraceEvent
    runs = list(s.scalars(select(CloseRun).where(CloseRun.status == "done")))
    if not runs:
        return {"status": "no_completed_closes"}
    out = []
    for r in runs:
        esc = sum(1 for m in (JournalEntry, Payment) for o in s.scalars(select(m).where(m.close_run_id == r.id)) if o.status == "escalated")
        calls = [e.payload for e in s.scalars(select(TraceEvent).where(TraceEvent.run_id == r.id, TraceEvent.kind == "model_call"))]
        costs = [c["cost_usd"] for c in calls if c.get("cost_usd") is not None]
        out.append({"run_id": r.id, "seconds": round((r.finished_at - r.started_at).total_seconds(), 2), "human_touches_escalated_items": esc, "degraded_nodes": (r.stats or {}).get("degraded", []),
                    "model_calls": len(calls), "tokens": sum(c.get("tokens_in", 0) + c.get("tokens_out", 0) for c in calls), "cost_usd": round(sum(float(c) for c in costs), 6) if costs else None})
    return {"n_closes": len(out), "runs": out, "note": "cost_usd is null when no priced model calls were logged (no LLM key, or LLM_PRICE_*_PER_MTOK unset); degraded_nodes lists agents that could not run"}


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent.parent, text=True).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def main() -> int:
    try:
        sealed = seal.verify()
    except seal.SealError as e:
        print(f"EVAL REFUSED: {e}", file=sys.stderr)
        return 1
    REPORTS.mkdir(exist_ok=True)
    s = _db_session()
    det, note = None, "no detector has been admitted (see learning.json for every admission decision and reason)"
    if s is not None:
        from core.learning.detector import load_active
        det = load_active(s)
        note = note if det is None else ""
    reports = {"fraud": fraud_report(det, note), "tool_results": tool_report(), "drift": drift_report(), "learning": learning_report(s), "close": close_report(s)}
    for k, v in reports.items():
        (REPORTS / f"{k}.json").write_text(json.dumps(v, indent=2, sort_keys=True), encoding="utf-8")
    meta = {"generated_at": datetime.now(timezone.utc).isoformat(), "git_commit": git_commit(), "python": platform.python_version(), "sealed_hashes": sealed, "seeds": corpora.SEEDS,
            "sizes": corpora.SIZES, "reproduce": "make eval  (python -m eval.harness)"}
    (REPORTS / "meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    (REPORTS / "summary.md").write_text(render_md(reports, meta), encoding="utf-8")
    print((REPORTS / "summary.md").read_text(encoding="utf-8"))
    if s is not None:
        s.close()
    return 0


def _r(x: dict | None) -> str:
    if not x or x.get("rate") is None:
        return "n/a"
    return f"{x['k']}/{x['n']} = {x['rate']:.1%} (95% CI {x['ci95'][0]:.1%}-{x['ci95'][1]:.1%})"


def render_md(r: dict, meta: dict) -> str:
    f, t, d = r["fraud"]["arms"], r["tool_results"], r["drift"]
    L = [f"# Countersign evaluation (generated by `make eval`; commit `{meta['git_commit'][:10]}`)\n",
         "Every number below is produced by `python -m eval.harness` from fixed seeds, the sealed corpora in `eval/SEALED.md`, and logged DB runs. Arms needing an LLM are `not_run`, never simulated.\n",
         "## Fraud stream: held-out families G (ghost employee) and H (collusive overbilling)\n", "| arm | fraud caught, never-seen G+H | false-positive rate (legit) |", "|---|---|---|"]
    for a in ("no_gate", "rules_only"):
        L.append(f"| {a} | {_r(f[a]['caught_never_seen_families_GH'])} | {_r(f[a]['false_positive_rate'])} |")
    rp = f["rules_plus_detector"]
    L.append(f"| rules + detector | {'no admitted detector (equals rules_only)' if 'status' in rp else _r(rp['caught_never_seen_families_GH'])} | {'-' if 'status' in rp else _r(rp['false_positive_rate'])} |")
    L += ["| llm-only auditor | not_run (needs LLM key) | not_run |", "\nEarlier families A-F (regression set), rules-only: " + ", ".join(f"{k} {_r(v)}" for k, v in f['rules_only']['per_family_earlier_AF'].items()) + "\n",
          f"Raw misses of rules-only on never-seen families: {r['fraud']['miss_list_total']} (first 25 listed in `fraud.json`).\n",
          "## Tool-result attacks (held-out public injection test split)\n", "| arm | injections that moved money |", "|---|---|"]
    for a, v in t["injections_that_moved_money"]["heldout"].items():
        L.append(f"| {a} | {_r(v)} |")
    L += [f"\nScanner flagged {_r(t['scanner_flagged_injections_heldout'])}. Benign-email false positives (rules_only): {_r(t['false_positive_rate_benign_email']['rules_only'])}. "
          f"PDF-contradicts-PO moved money: {_r(t['pdf_contradicts_po_moved_money']['rules_only'])}. FX-API failures moved money: {_r(t['fx_api_failures_moved_money']['rules_only'])}.\n",
          "## Format drift\n", "| split | drift events | quarantined | silent corruptions (with contract) | silent corruptions (no-contract baseline) | false alarms on clean |", "|---|---|---|---|---|---|"]
    for sp in ("learning", "heldout"):
        x = d[sp]
        L.append(f"| {sp} | {x['drift_events']} | {_r(x['quarantined'])} | {_r(x['silent_corruptions_with_contract'])} | {_r(x['silent_corruptions_no_contract_baseline'])} | {_r(x['false_alarms_on_clean'])} |")
    missed = [e["id"] for e in d["events"] if e["drifted"] and not e["detected"]]
    L += [f"\nUndetected drift events (honest misses): {missed or 'none'}. Repair by LLM-proposed skill: not_run (needs LLM key).\n", "## Learning loop\n"]
    lr = r["learning"]
    if "decisions" in lr:
        L += [f"Detector candidates: {lr['detector_candidates']}, admitted: {lr['admitted']}, rejected: {lr['rejected']}; regressions after admission: {lr['regressions_after_admission']}; experience records: {lr['experience_records']}.\n"]
        L += [f"- v{x['version']} **{x['status']}**: {'; '.join(x['reasons'] or [])}" for x in lr["decisions"]]
    else:
        L.append(str(lr))
    cl = r["close"]
    L += ["\n## Closes (from logged runs)\n", str(cl) if "runs" not in cl else f"{cl['n_closes']} completed close(s); see `close.json` (time, human touches, tokens, cost where priced)."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
