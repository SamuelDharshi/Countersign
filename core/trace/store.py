"""Append-only trace store (DB trigger rejects UPDATE/DELETE). Replay + fork read it back."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.db.models import TraceEvent

KINDS = ("model_call", "tool_call", "gate_verdict", "state_change")


class Tracer:
    """One per close run. Uses its own short transaction per event so a crash never loses already-logged events."""

    def __init__(self, engine, run_id: str):
        self.engine, self.run_id = engine, run_id

    def emit(self, kind: str, actor: str, payload: dict) -> int:
        assert kind in KINDS, kind
        with Session(self.engine) as s, s.begin():
            nxt = (s.scalar(select(func.coalesce(func.max(TraceEvent.seq), 0)).where(TraceEvent.run_id == self.run_id)) or 0) + 1
            s.add(TraceEvent(run_id=self.run_id, seq=nxt, kind=kind, actor=actor, payload=payload))
            return nxt


def read_events(s: Session, run_id: str, upto_seq: int | None = None) -> list[TraceEvent]:
    q = select(TraceEvent).where(TraceEvent.run_id == run_id).order_by(TraceEvent.seq)
    if upto_seq is not None:
        q = q.where(TraceEvent.seq <= upto_seq)
    return list(s.scalars(q))
