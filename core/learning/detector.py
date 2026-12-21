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


def train(cases: list[Case], seed: int = 0) -> Detector:
    X = np.array([vectorize(c.proposal, c.context) for c in cases])
    y = np.array([1 if c.label == "fraud" else 0 for c in cases])
    m = GradientBoostingClassifier(n_estimators=120, max_depth=3, learning_rate=0.1, subsample=0.8, random_state=seed)
    m.fit(X, y)
    return Detector(m)


def artifact_sha(d: Detector) -> str:
    return hashlib.sha256(d.to_bytes()).hexdigest()


def load_active(session) -> Detector | None:
    from sqlalchemy import select

    from core.db.models import ModelVersion
    mv = session.scalars(select(ModelVersion).where(ModelVersion.name == "detector", ModelVersion.status == "admitted").order_by(ModelVersion.version.desc())).first()
    return Detector.from_bytes(bytes(mv.artifact)) if mv and mv.artifact else None
