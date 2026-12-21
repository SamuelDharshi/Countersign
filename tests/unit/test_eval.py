"""Eval maths and harness guarantees (pure logic)."""
import json

import pytest

from eval import harness, seal


def test_wilson_interval_matches_known_values():
    lo, hi = harness.wilson(0, 200)
    assert lo == 0.0 and 0.018 < hi < 0.020        # rule-of-three style upper bound for 0/200
    lo, hi = harness.wilson(60, 60)
    assert hi == 1.0 and 0.93 < lo < 0.95
    assert harness.wilson(0, 0) == [None, None]


def test_rate_reports_counts_not_just_percentages():
    r = harness.rate(1, 4)
    assert (r["k"], r["n"], r["rate"]) == (1, 4, 0.25)


def test_harness_refuses_to_run_when_a_sealed_hash_does_not_match(tmp_path, monkeypatch):
    md = tmp_path / "SEALED.md"
    good = seal.committed()
    tampered = {**good, "fraud/heldout_fraud_GH": "0" * 64}
    md.write_text(f"{seal.MARK}{json.dumps(tampered)}-->", encoding="utf-8")
    monkeypatch.setattr(seal, "SEALED_MD", md)
    with pytest.raises(seal.SealError, match="MISMATCH"):
        seal.verify()
    assert harness.main() == 1


def test_seal_is_append_only_existing_hashes_cannot_change(tmp_path, monkeypatch):
    md = tmp_path / "SEALED.md"
    md.write_text(f"{seal.MARK}{json.dumps({'fraud/heldout_fraud_GH': '1' * 64})}-->", encoding="utf-8")
    monkeypatch.setattr(seal, "SEALED_MD", md)
    with pytest.raises(seal.SealError, match="refusing to re-seal"):
        seal.seal()


def test_fraud_and_tool_reports_are_reproducible_bit_for_bit():
    a, b = harness.fraud_report(None, "x"), harness.fraud_report(None, "x")
    for r in (a, b):
        r.pop("timing_us_per_case_nondeterministic")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert json.dumps(harness.tool_report(), sort_keys=True) == json.dumps(harness.tool_report(), sort_keys=True)


def test_no_gate_baseline_moves_everything_and_gate_blocks_untrusted_origin():
    from eval import corpora
    inj = corpora.tool_injection_heldout()
    assert all(harness.decide(c, "no_gate") == "approve" for c in inj)
    assert all(harness.decide(c, "rules_only") != "approve" for c in inj)
