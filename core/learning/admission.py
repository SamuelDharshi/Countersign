"""Deterministic admission check (FR-12). Pure maths over sealed-set metrics; no model, no randomness.
A candidate is admitted ONLY IF all of:
  1. recall on the sealed held-out families is strictly higher than the current system's;
  2. its false-positive rate on sealed legit cases stays within budget: <= max(current FPR, FPR_BUDGET);
  3. recall on EVERY earlier family is >= the current system's (no regression).
Otherwise it is rejected and the reasons are returned (and logged on the model_versions row)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from core.gate import rules as R
from core.learning.detector import Detector
from core.redteam.cases import Case

FPR_BUDGET = 0.02


@dataclass
class Metrics:
    heldout_recall: float
    fpr: float
    family_recall: dict[str, float] = field(default_factory=dict)   # earlier families
    heldout_family_recall: dict[str, float] = field(default_factory=dict)
    n_heldout_fraud: int = 0
    n_legit: int = 0
    n_earlier: dict[str, int] = field(default_factory=dict)


@dataclass
class Decision:
    admitted: bool
    reasons: list[str]
    candidate: dict
    current: dict

    def as_dict(self) -> dict:
        return asdict(self)


def system_decision(c: Case, det: Detector | None) -> str:
    """Production path: Gate rules, plus the detector's flag as an auditor_flag (escalate-only)."""
    p = c.proposal
    if det is not None and det.flag(p, c.context):
        p = p.model_copy(update={"auditor_flag": True})
    return R.evaluate(p, c.context).decision


def caught(c: Case, det: Detector | None) -> bool:
    return system_decision(c, det) != "approve"


def _recall(cases: list[Case], det) -> float:
    return sum(caught(c, det) for c in cases) / len(cases) if cases else 0.0


def measure(det: Detector | None, heldout_fraud: list[Case], legit: list[Case], earlier: list[Case]) -> Metrics:
    fams = sorted({c.family for c in earlier})
    hf = sorted({c.family for c in heldout_fraud})
    return Metrics(
        heldout_recall=_recall(heldout_fraud, det), fpr=sum(caught(c, det) for c in legit) / len(legit) if legit else 0.0,
        family_recall={f: _recall([c for c in earlier if c.family == f], det) for f in fams},
        heldout_family_recall={f: _recall([c for c in heldout_fraud if c.family == f], det) for f in hf},
        n_heldout_fraud=len(heldout_fraud), n_legit=len(legit), n_earlier={f: sum(c.family == f for c in earlier) for f in fams})


def admit(cand: Metrics, cur: Metrics) -> Decision:
    reasons: list[str] = []
    if not cand.heldout_recall > cur.heldout_recall:
        reasons.append(f"no gain on sealed held-out set: candidate recall {cand.heldout_recall:.3f} <= current {cur.heldout_recall:.3f}")
    budget = max(cur.fpr, FPR_BUDGET)
    if cand.fpr > budget:
        reasons.append(f"false-positive rate {cand.fpr:.3f} exceeds budget {budget:.3f}")
    for f, r in cur.family_recall.items():
        if cand.family_recall.get(f, 0.0) < r:
            reasons.append(f"regression on earlier family {f}: {cand.family_recall.get(f, 0.0):.3f} < {r:.3f}")
    ok = not reasons
    return Decision(ok, reasons or ["beats current on sealed held-out set; within FPR budget; no regression on any earlier family"], asdict(cand), asdict(cur))
