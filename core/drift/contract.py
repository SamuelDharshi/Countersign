"""Per-source schema contracts: types, units (via stats baselines), enums, null rules. Learned from known-good snapshots."""
from __future__ import annotations

import re
import statistics
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel

ENUM_MAX_DISTINCT = 12
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ColumnSpec(BaseModel):
    name: str
    type: str                      # 'number' | 'date' | 'str'
    nullable: bool
    enum: list[str] | None = None
    median_abs: float | None = None  # stats baseline for numeric columns (detects unit/scale shifts)
    required: bool = True


class Contract(BaseModel):
    source: str
    columns: list[ColumnSpec]

    def col(self, name: str) -> ColumnSpec | None:
        return next((c for c in self.columns if c.name == name), None)


def is_number(v: object) -> bool:
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        return True
    try:
        Decimal(str(v).strip())
        return str(v).strip() != ""
    except InvalidOperation:
        return False


def _blank(v: object) -> bool:
    return v is None or str(v).strip() == ""


def learn_contract(source: str, snapshots: list[list[dict]], required: list[str] | None = None) -> Contract:
    rows = [r for s in snapshots for r in s]
    cols = []
    for name in snapshots[0][0]:
        vals = [r.get(name) for r in rows]
        non_blank = [v for v in vals if not _blank(v)]
        numeric = bool(non_blank) and all(is_number(v) for v in non_blank)
        distinct = sorted({str(v) for v in non_blank})
        nz = [x for x in (abs(float(Decimal(str(v)))) for v in non_blank) if x != 0] if numeric else []
        cols.append(ColumnSpec(
            name=name, type="number" if numeric else "date" if (non_blank and all(ISO_DATE.match(str(v)) for v in non_blank)) else "str", nullable=len(non_blank) < len(vals),
            enum=distinct if (not numeric and 0 < len(distinct) <= ENUM_MAX_DISTINCT and not ISO_DATE.match(distinct[0])) else None,
            median_abs=statistics.median(nz) if nz else None, required=(name in required) if required is not None else True))
    return Contract(source=source, columns=cols)
