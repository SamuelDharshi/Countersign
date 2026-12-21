"""LLM proposes a repair ONLY as a typed DSL program (quoted-data rule applies to the sample rows); the deterministic verifier decides."""
from __future__ import annotations

from sqlalchemy.orm import Session

from core import llm
from core.config import ConfigError
from core.db.models import Quarantine
from core.drift import dsl
from core.drift.contract import Contract
from core.drift.detect import Violation
from core.drift.feed import admit_skill


def propose(contract: Contract, violations: list[Violation], sample: list[dict], tracer=None) -> dsl.Program:
    return llm.complete(
        dsl.Program,
        "A data feed changed format. Propose a repair as a program in the typed transform DSL (ops: rename, scale, unnest, enum_map, "
        "re_encode, cast; each op has an 'op' field). Map the NEW columns/values to the contract's columns. Do not invent data.",
        {"contract": contract.model_dump(), "violations": [v.__dict__ for v in violations], "sample_rows": sample[:20]}, actor="drift_repair", tracer=tracer)


def repair_quarantine(s: Session, q: Quarantine, source: str, rows: list[dict], held_out: list[list[dict]], violations: list[Violation],
                      contract: Contract, proposer=None, proposed_by: str = "llm", tracer=None) -> tuple[str, list[str]]:
    """propose -> verify on held-out snapshots -> admit as skill, or escalate (the quarantine stays open for a human).
    `proposer(contract, violations, rows, tracer) -> Program` defaults to the LLM; a human-authored program can be supplied the same way."""
    try:
        prog = (proposer or propose)(contract, violations, rows, tracer)
    except (ValueError, ConfigError) as e:
        q.status = "escalated"
        return "escalated", [f"no valid proposal: {e}"]
    ok, reasons, _sk = admit_skill(s, source, prog, rows, held_out, {"proposed_by": proposed_by, "quarantine_id": q.id, "violations": [v.kind for v in violations]})
    q.status = "repaired" if ok else "escalated"
    return q.status, reasons
