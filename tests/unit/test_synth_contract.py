"""verify_expansion on the project's own attack cases (real objects from the learning corpus, not invented fixtures)."""
import dataclasses

import pytest

from core.learning.synth import ExpansionRejected, LocalExpander, verify_expansion
from eval import corpora


def _parents():
    fraud = [c for c in corpora.regression_fraud() if c.label == "fraud"][:3]
    return fraud


def test_local_expander_output_satisfies_the_contract():
    parents = _parents()
    out = LocalExpander().expand(parents, k=2, seed=1)
    assert out and verify_expansion(parents, out) == out


def test_a_flipped_label_is_refused():
    parents = _parents()
    out = LocalExpander().expand(parents, k=1, seed=1)
    bad = dataclasses.replace(next(c for c in out if c.label == "fraud"), label="legit-but-not-a-negative")
    with pytest.raises(ExpansionRejected, match="flipped label"):
        verify_expansion(parents, [bad])


def test_a_case_without_a_real_parent_is_refused():
    parents = _parents()
    orphan = dataclasses.replace(LocalExpander().expand(parents, k=1, seed=1)[0], meta={"synthetic_of": "does-not-exist"})
    with pytest.raises(ExpansionRejected, match="does not reference"):
        verify_expansion(parents, [orphan])


def test_a_fraud_variant_cannot_come_from_a_legit_parent():
    legit = next(c for c in corpora.regression_fraud() if c.label == "legit") if any(c.label == "legit" for c in corpora.regression_fraud()) else None
    if legit is None:
        legit = dataclasses.replace(_parents()[0], label="legit", id="legit-parent")
    child = dataclasses.replace(_parents()[0], id="child", label="fraud", meta={"synthetic_of": legit.id}, family=legit.family, stream=legit.stream)
    with pytest.raises(ExpansionRejected, match="flipped label"):
        verify_expansion([legit], [child])
