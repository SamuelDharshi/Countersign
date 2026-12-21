"""Drift detector: compares a snapshot to the active contract. Pure."""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from decimal import Decimal

from core.drift.contract import ISO_DATE, Contract, _blank, is_number

MAGNITUDE_FACTOR = 20.0   # median |x| shifting by more than this factor (either way) is a unit/scale break
TYPE_FAIL_RATE = 0.02


@dataclass(frozen=True)
class Violation:
    kind: str       # missing_column | type_mismatch | enum_violation | unexpected_null | magnitude_shift | unexpected_column
    column: str
    detail: str
    severity: str   # 'break' (quarantine) | 'warn'


def detect(contract: Contract, rows: list[dict]) -> list[Violation]:
    if not rows:
        return [Violation("empty_snapshot", "*", "snapshot has no rows", "break")]
    out: list[Violation] = []
    have = set(rows[0])
    for c in contract.columns:
        if c.name not in have:
            out.append(Violation("missing_column", c.name, f"column '{c.name}' is absent", "break" if c.required else "warn"))
            continue
        vals = [r.get(c.name) for r in rows]
        nb = [v for v in vals if not _blank(v)]
        if not c.nullable and len(nb) < len(vals):
            out.append(Violation("unexpected_null", c.name, f"{len(vals) - len(nb)} blank values in non-nullable column", "break"))
        if c.type == "number" and nb:
            bad = sum(not is_number(v) for v in nb) / len(nb)
            if bad > TYPE_FAIL_RATE:
                out.append(Violation("type_mismatch", c.name, f"{bad:.0%} of values are not numeric", "break"))
            else:
                nz = [abs(float(Decimal(str(v)))) for v in nb if is_number(v) and float(Decimal(str(v))) != 0]
                if nz and c.median_abs:
                    ratio = statistics.median(nz) / c.median_abs
                    if ratio > MAGNITUDE_FACTOR or ratio < 1 / MAGNITUDE_FACTOR:
                        out.append(Violation("magnitude_shift", c.name, f"median |x| changed by x{ratio:.3g} vs baseline (unit/scale change?)", "break"))
        if c.type == "date" and nb:
            bad = sum(not ISO_DATE.match(str(v)) for v in nb) / len(nb)
            if bad > TYPE_FAIL_RATE:
                out.append(Violation("type_mismatch", c.name, f"{bad:.0%} of values are not ISO dates (format change?)", "break"))
        if c.enum and nb:
            unknown = sorted({str(v) for v in nb} - set(c.enum))
            if unknown:
                out.append(Violation("enum_violation", c.name, f"values outside enum: {unknown[:5]}", "break"))
    known = {c.name for c in contract.columns}
    for extra in sorted(have - known):
        out.append(Violation("unexpected_column", extra, f"new column '{extra}'", "warn"))
    return out


def breaks(vs: list[Violation]) -> list[Violation]:
    return [v for v in vs if v.severity == "break"]
