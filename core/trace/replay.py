"""Replay and fork. Replay reconstructs a close purely from the append-only log (no model is called again)."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import CloseRun, Proposal
from core.db.session import must_get
from core.trace.store import read_events

NODES = ("ingest", "reconcile", "accruals", "variance", "audit", "gate", "report")


def replay(s: Session, run_id: str, upto_seq: int | None = None) -> dict:
    ev = read_events(s, run_id, upto_seq)
    nodes: dict[str, dict[str, Any]] = {n: {"status": "pending", "attempts": 0} for n in NODES}
    tokens = cost_known = 0
    cost = 0.0
    for e in ev:
        p = e.payload or {}
        if e.kind == "state_change" and "node" in p:
            n = nodes[p["node"]]
            n["status"] = {"started": "running", "done": "done", "failed": "retrying", "rerouted_degraded": "degraded"}.get(p["status"], n["status"])
            n["attempts"] = max(n["attempts"], p.get("attempt", n["attempts"]))
            if p["status"] == "done":
                n["result"] = p.get("result")
        elif e.kind == "model_call":
            tokens += p.get("tokens_in", 0) + p.get("tokens_out", 0)
            if p.get("cost_usd") is not None:
                cost, cost_known = cost + float(p["cost_usd"]), cost_known + 1
    return {"run_id": run_id, "upto_seq": upto_seq, "nodes": nodes, "tokens": tokens, "cost_usd": cost if cost_known else None,
            "events": [{"seq": e.seq, "kind": e.kind, "actor": e.actor, "payload": e.payload, "at": e.created_at.isoformat()} for e in ev]}


def completed_nodes_at(s: Session, run_id: str, upto_seq: int) -> list[str]:
    r = replay(s, run_id, upto_seq)
    return [n for n, v in r["nodes"].items() if v["status"] in ("done", "degraded")]


def fork_plan(s: Session, run_id: str, from_seq: int) -> dict:
    """Describe a fork: which nodes are kept (already done at from_seq) and which will re-execute on the new run."""
    kept = completed_nodes_at(s, run_id, from_seq)
    return {"kept_nodes": kept, "rerun_nodes": [n for n in NODES if n not in kept]}


def fork_run(s: Session, run_id: str, from_seq: int) -> tuple[CloseRun, list[str]]:
    """Create a new CloseRun that inherits proposals produced by the kept nodes (re-keyed, pending) so the remaining nodes
    re-execute from that point. Gate outputs of the original run are untouched (the ledger is never rewritten)."""
    src = must_get(s, CloseRun, run_id)
    kept = completed_nodes_at(s, run_id, from_seq)
    new = CloseRun(company_id=src.company_id, period=src.period, seed=src.seed, mode=src.mode, stats={"forked_from": run_id, "from_seq": from_seq})
    s.add(new)
    s.flush()
    if "gate" not in kept:
        for pr in s.scalars(select(Proposal).where(Proposal.close_run_id == run_id)):
            payload = {**pr.payload, "close_run_id": new.id, "idempotency_key": f"{pr.idempotency_key}:fork:{new.id}"}
            s.add(Proposal(company_id=pr.company_id, close_run_id=new.id, kind=pr.kind, proposed_by=pr.proposed_by, payload=payload,
                           instruction_source_kind=pr.instruction_source_kind, instruction_source_doc_ids=pr.instruction_source_doc_ids,
                           reasoning=pr.reasoning, auditor_findings=pr.auditor_findings, idempotency_key=payload["idempotency_key"]))
    return new, kept
