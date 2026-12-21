"""Learning loop (FR-10..12): experience records -> synthetic cases -> candidate detector -> deterministic admission -> register.
Refuses to run unless the sealed corpora still match the hashes committed in eval/SEALED.md."""
from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import asdict

import sklearn
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.db.models import ExperienceRecord, ModelVersion
from core.learning import admission as AD
from core.learning import detector as D
from core.learning.synth import Expander, default_expander
from core.proposals import ProposalIn
from core.redteam.cases import Case, corpus_sha256
from core.redteam.serde import context_from_dict
from eval import corpora, seal


def experience_to_cases(recs: list[ExperienceRecord]) -> list[Case]:
    out = []
    for r in recs:
        f = r.features or {}
        if not f.get("context") or not f.get("payload") or r.label not in ("fraud", "legit"):
            continue  # only labelled decisions with captured facts can seed variants
        out.append(Case(f"exp-{r.id}", "fraud", r.family if r.label == "fraud" else "legit-experience", r.label,
                        ProposalIn.model_validate(f["payload"]), context_from_dict(f["context"]), {"experience_id": r.id}))
    return out


def current_detector(s: Session) -> D.Detector | None:
    return D.load_active(s)


def choose_active(versions: list[tuple[int, str]]) -> int | None:
    """Pure: highest version whose status is 'admitted' (rolled_back / rejected / candidate are never active)."""
    ok = [v for v, st in versions if st == "admitted"]
    return max(ok) if ok else None


def run_learning(s: Session, *, seed: int = 0, expander: Expander | None = None, k: int = 8) -> dict:
    sealed_hashes = seal.verify()  # raises SealError on any mismatch: no learning on a tampered/unsealed benchmark
    recs = list(s.scalars(select(ExperienceRecord).order_by(ExperienceRecord.created_at)))
    seeds = experience_to_cases(recs)
    synth = (expander or default_expander()).expand(seeds, k, seed) if seeds else []
    base = corpora.learn_fraud() + corpora.learn_legit()
    train_cases = base + synth + seeds
    cand = D.train(train_cases, seed=seed)
    hf, hl, rg = corpora.heldout_fraud(), corpora.heldout_legit(), corpora.regression_fraud()
    cur_det = current_detector(s)
    cur_m, cand_m = AD.measure(cur_det, hf, hl, rg), AD.measure(cand, hf, hl, rg)
    dec = AD.admit(cand_m, cur_m)
    n = (s.scalar(select(func.coalesce(func.max(ModelVersion.version), 0)).where(ModelVersion.name == "detector")) or 0) + 1
    mv = ModelVersion(
        name="detector", version=n, status="admitted" if dec.admitted else "rejected", artifact=cand.to_bytes(),
        provenance={"seed": seed, "training_corpus_sha256": corpus_sha256(train_cases), "n_train": len(train_cases), "n_base": len(base),
                    "n_synthetic": len(synth), "experience_ids": [r.id for r in recs], "sealed_hashes": sealed_hashes, "threshold": cand.threshold,
                    "artifact_sha256": hashlib.sha256(cand.to_bytes()).hexdigest(), "sklearn": sklearn.__version__, "python": platform.python_version()},
        admission=dec.as_dict())
    s.add(mv)
    s.flush()
    return {"version": n, "admitted": dec.admitted, "reasons": dec.reasons, "candidate": asdict(cand_m), "current": asdict(cur_m)}


def rollback(s: Session) -> int | None:
    """Mark the active detector rolled_back so the previous admitted version becomes active again. Returns the new active version."""
    vs = list(s.scalars(select(ModelVersion).where(ModelVersion.name == "detector").order_by(ModelVersion.version)))
    act = choose_active([(v.version, v.status) for v in vs])
    if act is None:
        return None
    next(v for v in vs if v.version == act).status = "rolled_back"
    s.flush()
    return choose_active([(v.version, v.status if v.version != act else "rolled_back") for v in vs])


if __name__ == "__main__":
    from core.config import validate_or_exit
    from core.db.session import session_scope
    validate_or_exit(("core",))
    with session_scope() as s_:
        print(json.dumps(run_learning(s_), indent=1, default=str))
