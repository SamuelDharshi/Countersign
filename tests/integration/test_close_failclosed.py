"""Real Postgres + real LangGraph checkpointer. No LLM key is set in this environment, so Accruals and the Auditor
fail for real (ConfigError). Expected: retries -> rerouted/degraded -> Gate FAILS CLOSED (nothing auto-approved)."""
import os

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.agents.coordinator import NODES, run_close
from core.db.models import Company, JournalEntry, Payment, Proposal, TraceEvent

pytestmark = pytest.mark.integration


@pytest.mark.skipif(bool(os.environ.get("LLM_API_KEY")), reason="this test asserts behaviour when the LLM is unavailable")
def test_auditor_down_means_nothing_is_auto_approved(engine):
    with Session(engine) as s:
        co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
    run_id = run_close(co.id, "2024-06", sleep=lambda _s: None)
    with Session(engine) as s:
        statuses = [r[0] for r in s.execute(select(JournalEntry.status).where(JournalEntry.close_run_id == run_id))]
        statuses += [r[0] for r in s.execute(select(Payment.status).where(Payment.close_run_id == run_id))]
        assert statuses, "the close should have produced gate-processed proposals"
        assert "posted" not in statuses and set(statuses) <= {"escalated", "blocked"}
        ev = list(s.scalars(select(TraceEvent).where(TraceEvent.run_id == run_id).order_by(TraceEvent.seq)))
        nodes_done = [e.payload["node"] for e in ev if e.kind == "state_change" and e.payload.get("status") in ("done", "rerouted_degraded")]
        assert nodes_done == list(NODES)
        assert any(e.payload.get("status") == "rerouted_degraded" and e.payload["node"] == "audit" for e in ev)
        assert s.scalar(select(func.count()).select_from(Proposal).where(Proposal.close_run_id == run_id, Proposal.status == "pending")) == 0


def test_crash_mid_close_resumes_from_last_checkpoint_without_rerunning_done_nodes(engine):
    with Session(engine) as s:
        co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
    run_id = run_close(co.id, "2024-06", sleep=lambda _s: None, pause_before=["audit"])  # process "dies" before the audit node
    with Session(engine) as s:
        seen = [(e.payload["node"], e.payload["status"]) for e in s.scalars(select(TraceEvent).where(TraceEvent.run_id == run_id).order_by(TraceEvent.seq))
                if e.kind == "state_change" and "node" in e.payload]
    assert ("audit", "started") not in seen and ("variance", "done") in seen
    run_close(co.id, "2024-06", run_id=run_id, sleep=lambda _s: None)  # resume
    with Session(engine) as s:
        ev = [(e.payload["node"], e.payload["status"]) for e in s.scalars(select(TraceEvent).where(TraceEvent.run_id == run_id).order_by(TraceEvent.seq))
              if e.kind == "state_change" and "node" in e.payload]
    assert ev.count(("ingest", "started")) == 1 and ev.count(("reconcile", "done")) == 1  # done work was not repeated
    assert ("report", "done") in ev
