"""Coordinator (FR-2): builds the close as a LangGraph task graph
ingest -> reconcile -> accruals -> variance -> audit -> gate -> report
with Postgres checkpoints (resume after crash), retry with exponential backoff, and rerouting on agent failure.

Reroute policy (fail closed): if an agent exhausts its retries the node is recorded as degraded and the close continues
with the remaining nodes. A missing Auditor review makes the Gate escalate every proposal (R-AUDIT-01); a missing
Reconciler/Accruals result simply means those proposals do not exist, and the exception is surfaced in the report.
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.agents import agents as A
from core.agents.base import AgentContext
from core.config import database_url, validate_or_exit
from core.db.checkpoint_schema import require_current
from core.db.models import BankLine, CloseRun, Company, Invoice, Proposal
from core.db.session import get_engine, must_get
from core.gate.service import process_proposal
from core.tools.ledger_read import period_bounds
from core.trace.store import Tracer

NODES = ("ingest", "reconcile", "accruals", "variance", "audit", "gate", "report")
RETRIES, BASE_DELAY = 3, 1.0


class CloseState(TypedDict, total=False):
    run_id: str
    company_id: str
    period: str
    completed: list[str]
    degraded: list[str]
    stats: dict


def _node(name: str, fn, *, sleep=time.sleep):
    def run(state: CloseState) -> CloseState:
        engine = get_engine()
        tracer = Tracer(engine, state["run_id"])
        completed, degraded, stats = list(state.get("completed", [])), list(state.get("degraded", [])), dict(state.get("stats", {}))
        if name in completed:
            return {}
        last: Exception | None = None
        for attempt in range(RETRIES):
            tracer.emit("state_change", "coordinator", {"node": name, "status": "started", "attempt": attempt + 1})
            try:
                with Session(engine) as s, s.begin():
                    ctx = AgentContext(s, state["company_id"], state["run_id"], state["period"], tracer)
                    stats[name] = fn(ctx)
                tracer.emit("state_change", "coordinator", {"node": name, "status": "done", "result": stats[name]})
                return {"completed": completed + [name], "degraded": degraded, "stats": stats}
            except Exception as e:  # noqa: BLE001 - any agent/tool failure is retried, then rerouted (fail closed)
                last = e
                tracer.emit("state_change", "coordinator", {"node": name, "status": "failed", "attempt": attempt + 1, "error": repr(e)[:500]})
                if attempt < RETRIES - 1:
                    sleep(BASE_DELAY * 2**attempt)
        tracer.emit("state_change", "coordinator", {"node": name, "status": "rerouted_degraded", "error": repr(last)[:500]})
        return {"completed": completed + [name], "degraded": degraded + [name], "stats": {**stats, name: {"error": repr(last)[:300]}}}
    return run


def _ingest(ctx: AgentContext) -> dict:
    a, b = period_bounds(ctx.period)
    n_bank = ctx.s.scalar(select(func.count()).select_from(BankLine).where(BankLine.company_id == ctx.company_id, BankLine.posted_date.between(a, b)))
    n_inv = ctx.s.scalar(select(func.count()).select_from(Invoice).where(Invoice.company_id == ctx.company_id, Invoice.invoice_date.between(a, b)))
    if not n_bank and not n_inv:
        raise RuntimeError(f"nothing ingested for {ctx.period}: run the seed/ingestion first")
    return {"bank_lines": n_bank, "invoices": n_inv}


def _gate(ctx: AgentContext) -> dict:
    counts = {"approve": 0, "block": 0, "escalate": 0}
    for row in ctx.s.scalars(select(Proposal).where(Proposal.close_run_id == ctx.run_id, Proposal.status == "pending")):
        v, _ = process_proposal(ctx.s, row, ctx.tracer)
        counts[v.decision] += 1
    return counts


def _report(ctx: AgentContext) -> dict:
    run = must_get(ctx.s, CloseRun, ctx.run_id)
    run.finished_at, run.status = datetime.now(timezone.utc), "done"
    return {"seconds": round((run.finished_at - run.started_at).total_seconds(), 2)}


FNS = {"ingest": _ingest, "reconcile": A.reconcile, "accruals": A.accruals, "variance": A.variance, "audit": A.audit,
       "gate": _gate, "report": _report}


def build_graph(sleep=time.sleep):
    g = StateGraph(CloseState)
    for n in NODES:
        g.add_node(n, _node(n, FNS[n], sleep=sleep))
    g.add_edge(START, NODES[0])
    for a, b in zip(NODES, NODES[1:], strict=False):
        g.add_edge(a, b)
    g.add_edge(NODES[-1], END)
    return g


def _pg_url() -> str:
    return database_url().replace("postgresql+psycopg://", "postgresql://", 1)


def run_close(company_id: str, period: str, *, seed: int = 0, mode: str = "normal", run_id: str | None = None, sleep=time.sleep,
              pause_before: list[str] | None = None, completed: list[str] | None = None) -> str:
    """Start (or, with an existing run_id, RESUME from the last checkpoint) a close. Returns the run id."""
    engine = get_engine()
    with Session(engine) as s, s.begin():
        if run_id is None:
            run = CloseRun(company_id=company_id, period=period, seed=seed, mode=mode)
            s.add(run)
            s.flush()
            run_id = run.id
        elif s.get(CloseRun, run_id) is None:
            raise ValueError(f"unknown close run {run_id}")
    cfg = {"configurable": {"thread_id": run_id}}
    require_current(database_url())  # schema is owned by Alembic 0006; verify only, never create at runtime
    with PostgresSaver.from_conn_string(_pg_url()) as cp:
        graph = build_graph(sleep).compile(checkpointer=cp, interrupt_before=pause_before or [])
        if graph.get_state(cfg).next:  # mid-flight checkpoint exists: resume from it
            graph = build_graph(sleep).compile(checkpointer=cp)
            graph.invoke(None, cfg)
        else:
            graph.invoke({"run_id": run_id, "company_id": company_id, "period": period, "completed": completed or [], "degraded": [], "stats": {}}, cfg)
        final = graph.get_state(cfg).values
    with Session(engine) as s, s.begin():
        run = must_get(s, CloseRun, run_id)
        run.stats = {"nodes": final.get("stats", {}), "degraded": final.get("degraded", [])}
        if run.status != "done":
            run.status = "failed"
    return run_id


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", default="2024-06")
    ap.add_argument("--company")
    ap.add_argument("--resume")
    a = ap.parse_args()
    validate_or_exit(("core", "llm"))
    with Session(get_engine()) as s:
        co = s.get(Company, a.company) if a.company else s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
    if co is None:
        raise SystemExit("company not found (use --company <id>, or seed the synthetic company first)")
    print(run_close(co.id, a.period, run_id=a.resume))


if __name__ == "__main__":
    main()
