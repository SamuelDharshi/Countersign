"""FR-10: every human correction/rejection and every miss becomes a structured experience record."""
from __future__ import annotations

from sqlalchemy.orm import Session

from core.db.models import ExperienceRecord, JournalEntry, Payment, Proposal
from core.gate.service import build_context
from core.proposals import ProposalIn
from core.redteam.serde import context_to_dict

FAMILY_BY_RULE = {"R-PROV": "instruction_injection", "R-VEND": "vendor_master", "R-DUP": "duplicate", "R-SPLIT": "split_invoice",
                  "R-ROUND": "round_trip", "R-FX": "fx", "R-EVID": "evidence_conflict", "R-LIMIT": "limit"}


def family_for(rule_ids: list[str]) -> str:
    for r in rule_ids:
        for prefix, fam in FAMILY_BY_RULE.items():
            if r.startswith(prefix):
                return fam
    return "other"


def record(s: Session, subject, subject_type: str, kind: str, label: str, reason: str) -> ExperienceRecord:
    """kind: 'correction' (human overrode/rejected an item) | 'miss' (an item the system approved was later found bad)."""
    verdict = subject.gate_verdict or {}
    prop = s.get(Proposal, (subject.evidence or {}).get("proposal_id"))
    features = {"kind": subject_type, "amount": str(getattr(subject, "amount", "") or ""), "currency": getattr(subject, "currency", None),
                "instruction_source_kind": subject.instruction_source_kind, "rule_ids": verdict.get("rule_ids", []),
                "auditor_findings": prop.auditor_findings if prop else [], "payload": prop.payload if prop else {}}
    ctx = None
    if prop is not None and prop.kind == "payment":
        ctx = context_to_dict(build_context(s, ProposalIn.model_validate(prop.payload)))
    features["context"] = ctx
    rec = ExperienceRecord(company_id=subject.company_id, kind=kind, family=family_for(verdict.get("rule_ids", [])), subject_type=subject_type,
                           subject_id=subject.id, features=features, label=label, reason=reason)
    s.add(rec)
    s.flush()
    return rec


_ = (JournalEntry, Payment)
