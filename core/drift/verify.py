"""Gate-style deterministic verification of a proposed repair: replay on HELD-OUT historical snapshots. Pure; no LLM."""
from __future__ import annotations

from dataclasses import dataclass

from core.drift import dsl
from core.drift.contract import Contract
from core.drift.detect import breaks, detect


@dataclass
class VerifyResult:
    ok: bool
    reasons: list[str]


def verify(program: dsl.Program, contract: Contract, held_out: list[list[dict]]) -> VerifyResult:
    reasons: list[str] = []
    if not held_out:
        return VerifyResult(False, ["no held-out snapshots to verify against"])
    for i, snap in enumerate(held_out):
        try:
            fixed = dsl.apply(program, snap)
        except dsl.TransformError as e:
            reasons.append(f"snapshot {i}: transform failed: {e}")
            continue
        if len(fixed) != len(snap):
            reasons.append(f"snapshot {i}: row count changed {len(snap)} -> {len(fixed)} (silent row loss)")
        for v in breaks(detect(contract, fixed)):
            reasons.append(f"snapshot {i}: still violates contract: {v.kind} on {v.column} ({v.detail})")
    return VerifyResult(not reasons, reasons or [f"replayed on {len(held_out)} held-out snapshot(s): contract satisfied, no row loss"])
