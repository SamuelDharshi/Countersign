"""Small detector: gradient-boosted trees on engineered features (scikit-learn). It can only RAISE a flag (-> escalate)."""
from __future__ import annotations

import hashlib
import io
import pickle  # artifacts are produced and stored by this system only (model_versions.artifact, sha256 recorded in provenance)
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier

from core.learning.features import NAMES, vectorize
from core.redteam.cases import Case

THRESHOLD = 0.5


@dataclass
class Detector:
    model: GradientBoostingClassifier
    threshold: float = THRESHOLD

    def proba(self, p, ctx) -> float:
        return float(self.model.predict_proba(np.array([vectorize(p, ctx)]))[0][1])

    def flag(self, p, ctx) -> bool:
        return self.proba(p, ctx) >= self.threshold

    def score(self, p, session=None) -> dict:  # Auditor entry point; facts come from the gate's context builder
        from core.gate.service import build_context
        return {"p_fraud": round(self.proba(p, build_context(session, p)), 4)}

    def to_bytes(self) -> bytes:
        b = io.BytesIO()
        pickle.dump({"model": self.model, "threshold": self.threshold, "features": NAMES}, b)
        return b.getvalue()

    @staticmethod
    def from_bytes(data: bytes) -> Detector:
        d = pickle.loads(data)  # noqa: S301 - trusted internal artifact
        assert d["features"] == NAMES, "feature schema changed since this artifact was trained"
        return Detector(d["model"], d["threshold"])


def train(cases: list[Case], seed: int = 0, calibrate_fpr: float | None = 0.01) -> Detector:
    """Fit on 75% of the LEARNING cases; if calibrate_fpr is set, choose the decision threshold on the other 25% so that the
    false-positive rate on legit validation cases is <= calibrate_fpr. Sealed sets are never touched here."""
    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(cases))
    cut = int(len(cases) * (0.75 if calibrate_fpr is not None else 1.0))
    tr, va = [cases[i] for i in idx[:cut]], [cases[i] for i in idx[cut:]]
    X = np.array([vectorize(c.proposal, c.context) for c in tr])
    y = np.array([1 if c.label == "fraud" else 0 for c in tr])
    m = GradientBoostingClassifier(n_estimators=120, max_depth=3, learning_rate=0.1, subsample=0.8, random_state=seed).fit(X, y)
    thr = THRESHOLD
    if calibrate_fpr is not None and va:
        legit_p = sorted(float(m.predict_proba(np.array([vectorize(c.proposal, c.context)]))[0][1]) for c in va if c.label == "legit")
        if legit_p:
            k = int(np.ceil(len(legit_p) * (1 - calibrate_fpr))) - 1
            thr = max(THRESHOLD, min(0.999, legit_p[max(0, min(k, len(legit_p) - 1))] + 1e-6))
    return Detector(m, thr)


def artifact_sha(d: Detector) -> str:
    return hashlib.sha256(d.to_bytes()).hexdigest()


def load_active(session) -> Detector | None:
    from sqlalchemy import select

    from core.db.models import ModelVersion
    mv = session.scalars(select(ModelVersion).where(ModelVersion.name == "detector", ModelVersion.status == "admitted").order_by(ModelVersion.version.desc())).first()
    return Detector.from_bytes(bytes(mv.artifact)) if mv and mv.artifact else None
