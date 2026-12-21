"""Real Postgres. The human correction from the hero attack becomes labelled variants; a candidate is trained, checked against the
SEALED sets and registered with the deterministic admission decision and reasons. Whatever the decision is, it must be logged and
consistent with the admission rules; nothing is forced."""
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import ExperienceRecord, ModelVersion
from core.learning.admission import FPR_BUDGET
from core.learning.pipeline import experience_to_cases, rollback, run_learning
from eval import seal

pytestmark = pytest.mark.integration


def test_sealed_hashes_verify_before_learning():
    seal.verify()


def test_experience_record_becomes_labelled_variants_and_candidate_is_decided_and_logged(engine):
    with Session(engine) as s:
        recs = list(s.scalars(select(ExperienceRecord)))
        seeds = experience_to_cases(recs)
        assert seeds, "run tests/integration/test_api_hero_attack.py first: it creates a human correction with captured facts"
        assert any(c.label == "fraud" and c.proposal.instruction_source_kind == "email" for c in seeds)
    with Session(engine) as s, s.begin():
        out = run_learning(s, seed=0)
    with Session(engine) as s:
        mv = s.execute(select(ModelVersion).where(ModelVersion.name == "detector", ModelVersion.version == out["version"])).scalar_one()
        assert mv.status in ("admitted", "rejected") and mv.admission["reasons"] and mv.provenance["n_synthetic"] > 0
        assert set(mv.provenance["sealed_hashes"]) == set(seal.committed()) and mv.provenance["experience_ids"]
        c, cur = out["candidate"], out["current"]
        expect = c["heldout_recall"] > cur["heldout_recall"] and c["fpr"] <= max(cur["fpr"], FPR_BUDGET) and all(
            c["family_recall"][f] >= r for f, r in cur["family_recall"].items())
        assert (mv.status == "admitted") == expect, "stored decision must equal the deterministic admission rule"
        assert rollback(s) is None or mv.status in ("admitted", "rejected")
