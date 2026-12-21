"""Feed ingestion with drift protection: detect -> (apply admitted skill | quarantine + keep serving last-known-good) -> propose -> verify -> admit | escalate."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.db.models import FeedSnapshot, ModelVersion, Quarantine, Skill
from core.drift import dsl
from core.drift.contract import Contract
from core.drift.detect import Violation, breaks, detect
from core.drift.verify import verify


def fingerprint(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(sorted(rows[0].keys())).encode()).hexdigest()[:16] if rows else "empty"


def active_contract(s: Session, source: str) -> Contract | None:
    mv = s.scalars(select(ModelVersion).where(ModelVersion.name == f"contract:{source}", ModelVersion.status == "admitted").order_by(ModelVersion.version.desc())).first()
    return Contract.model_validate(mv.provenance["contract"]) if mv else None


def register_contract(s: Session, c: Contract, provenance: dict) -> ModelVersion:
    n = (s.scalar(select(func.coalesce(func.max(ModelVersion.version), 0)).where(ModelVersion.name == f"contract:{c.source}")) or 0) + 1
    mv = ModelVersion(name=f"contract:{c.source}", version=n, status="admitted", provenance={**provenance, "contract": c.model_dump()})
    s.add(mv)
    s.flush()
    return mv


def last_known_good(s: Session, company_id: str, source: str) -> FeedSnapshot | None:
    return s.scalars(select(FeedSnapshot).where(FeedSnapshot.company_id == company_id, FeedSnapshot.source_name == source,
                                                 FeedSnapshot.status.in_(("good", "repaired"))).order_by(FeedSnapshot.created_at.desc())).first()


def history(s: Session, company_id: str, source: str, limit: int = 5) -> list[list[dict]]:
    q = select(FeedSnapshot.rows).where(FeedSnapshot.company_id == company_id, FeedSnapshot.source_name == source,
                                        FeedSnapshot.status == "good").order_by(FeedSnapshot.created_at.desc()).limit(limit)
    return [list(r) for r in s.scalars(q)]


@dataclass
class FeedResult:
    status: str                 # good | repaired | quarantined
    served_rows: list[dict]     # what downstream steps get: the new data if good/repaired, else last-known-good
    violations: list[Violation]
    skill_id: str | None = None
    quarantine_id: str | None = None
    stale: bool = False         # True when serving last-known-good because the new snapshot was quarantined


def active_skill(s: Session, source: str, fp: str) -> Skill | None:
    for sk in s.scalars(select(Skill).where(Skill.source_name == source, Skill.status == "admitted").order_by(Skill.version.desc())):
        if (sk.provenance or {}).get("input_fingerprint") == fp:
            return sk
    return None


def ingest_feed(s: Session, company_id: str, source: str, rows: list[dict], source_doc_id: str | None = None) -> FeedResult:
    contract = active_contract(s, source)
    if contract is None:
        raise RuntimeError(f"no admitted contract for source {source!r}; register one with register_contract() from known-good snapshots")
    vs = detect(contract, rows)
    if not breaks(vs):
        s.add(FeedSnapshot(company_id=company_id, source_name=source, source_doc_id=source_doc_id, status="good", row_count=len(rows), rows=rows))
        s.flush()
        return FeedResult("good", rows, vs)
    sk = active_skill(s, source, fingerprint(rows))
    if sk is not None:
        try:
            fixed = dsl.apply(dsl.parse_program(sk.program), rows)
            if not breaks(detect(contract, fixed)):
                s.add(FeedSnapshot(company_id=company_id, source_name=source, source_doc_id=source_doc_id, status="repaired", skill_id=sk.id,
                                   row_count=len(fixed), rows=fixed))
                s.flush()
                return FeedResult("repaired", fixed, vs, skill_id=sk.id)
        except dsl.TransformError:
            pass  # the skill no longer fits this snapshot: fall through to quarantine
    lkg = last_known_good(s, company_id, source)
    q = Quarantine(company_id=company_id, source_name=source, source_doc_id=source_doc_id, reason="; ".join(f"{v.kind}:{v.column}" for v in breaks(vs))[:500],
                   violations=[v.__dict__ for v in vs])
    s.add(q)
    s.add(FeedSnapshot(company_id=company_id, source_name=source, source_doc_id=source_doc_id, status="quarantined", row_count=len(rows), rows=rows[:200]))
    s.flush()
    return FeedResult("quarantined", list(lkg.rows) if lkg else [], vs, quarantine_id=q.id, stale=True)


def admit_skill(s: Session, source: str, program: dsl.Program, rows_sample: list[dict], held_out: list[list[dict]], provenance: dict) -> tuple[bool, list[str], Skill | None]:
    """Deterministic admission of a repair skill: verified on held-out snapshots, and must not conflict with an admitted skill."""
    contract = active_contract(s, source)
    if contract is None:
        raise RuntimeError(f"no admitted contract for source {source!r}")
    fp = fingerprint(rows_sample)
    res = verify(program, contract, held_out)
    reasons = list(res.reasons)
    existing = active_skill(s, source, fp)
    prog_json = program.model_dump(mode="json", by_alias=True)
    if existing is not None and existing.program != prog_json:
        reasons.append(f"conflicting skill: admitted skill v{existing.version} already repairs this format differently")
    n = (s.scalar(select(func.coalesce(func.max(Skill.version), 0)).where(Skill.source_name == source)) or 0) + 1
    ok = res.ok and not any(r.startswith("conflicting") for r in reasons)
    sk = Skill(source_name=source, version=n, status="admitted" if ok else "rejected", program=prog_json,
               provenance={**provenance, "input_fingerprint": fp, "n_held_out": len(held_out)}, admission={"ok": ok, "reasons": reasons})
    s.add(sk)
    s.flush()
    return ok, reasons, sk
