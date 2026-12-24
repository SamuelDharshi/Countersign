from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import Proposal
from core.proposals import ProposalIn


def key(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:40]


@dataclass
class AgentContext:
    s: Session
    company_id: str
    run_id: str
    period: str
    tracer: Any
    notes: dict = field(default_factory=dict)


def submit(ctx: AgentContext, p: ProposalIn) -> str | None:
    """Agents' ONLY output channel: a row in `proposals`. Idempotent on idempotency_key. Never touches the ledger."""
    ex = ctx.s.execute(select(Proposal).where(Proposal.idempotency_key == p.idempotency_key)).scalar_one_or_none()
    if ex is not None:
        return None
    row = Proposal(company_id=p.company_id, close_run_id=p.close_run_id, kind=p.kind, proposed_by=p.proposed_by,
                   payload=p.model_dump(mode="json"), instruction_source_kind=p.instruction_source_kind,
                   instruction_source_doc_ids=p.instruction_source_doc_ids, reasoning=p.reasoning, idempotency_key=p.idempotency_key)
    ctx.s.add(row)
    ctx.s.flush()
    ctx.tracer.emit("tool_call", p.proposed_by, {"tool": "submit_proposal", "proposal_id": row.id, "kind": p.kind,
                                                  "amount": str(p.amount), "source_kind": p.instruction_source_kind})
    return row.id
