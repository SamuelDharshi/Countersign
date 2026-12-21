"""Admission check: pure maths over metrics (no model, no randomness)."""
from core.learning.admission import FPR_BUDGET, Metrics, admit
from core.learning.pipeline import choose_active

CUR = Metrics(heldout_recall=0.20, fpr=0.0, family_recall={"A": 1.0, "B": 0.9})


def _m(rec, fpr, a=1.0, b=0.9):
    return Metrics(heldout_recall=rec, fpr=fpr, family_recall={"A": a, "B": b})


def test_admitted_only_when_all_three_conditions_hold():
    d = admit(_m(0.35, 0.01), CUR)
    assert d.admitted and "no regression" in d.reasons[0]


def test_rejected_without_strict_gain():
    assert not admit(_m(0.20, 0.0), CUR).admitted


def test_rejected_over_fpr_budget_with_reason():
    d = admit(_m(0.9, FPR_BUDGET + 0.001), CUR)
    assert not d.admitted and "false-positive" in d.reasons[0]


def test_rejected_on_regression_of_any_earlier_family_even_with_big_gain():
    d = admit(_m(0.9, 0.0, a=0.99), CUR)
    assert not d.admitted and any("regression on earlier family A" in r for r in d.reasons)


def test_all_failures_are_reported_together():
    d = admit(_m(0.1, 0.5, b=0.1), CUR)
    assert len(d.reasons) == 3


def test_rollback_selection_ignores_rejected_and_rolled_back():
    assert choose_active([(1, "admitted"), (2, "rejected"), (3, "admitted"), (4, "rolled_back")]) == 3
    assert choose_active([(1, "admitted"), (3, "rolled_back")]) == 1
    assert choose_active([(1, "rejected")]) is None
