"""Format-drift stream (FR-14 stream 3). Two kinds of event, ALWAYS labelled:
  real_historical : the genuine Oklahoma GL FY24Q3->Q4 change (and the FY25Q1 revert, which must NOT alarm)   [data/drift/events.json]
  injected        : controlled mutations applied to REAL snapshot rows (and to the synthetic company's bank feed), each with a known ground truth.
Split: LEARNING = real E1 + injected on FY24Q2 rows; HELD-OUT = injected on FY24Q3 rows + the whole unseen bank-feed source."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "raw" / "drift"
N = 3000


@dataclass
class Event:
    id: str
    source: str
    kind: str            # real_historical | injected
    split: str           # learn | heldout
    drifted: bool        # ground truth: does this snapshot violate the contract?
    rows: list[dict]
    truth_rows: list[dict] | None   # the uncorrupted rows (injected events only) -> lets us detect silent corruption
    note: str = ""


def load_real(name: str, n: int = N) -> list[dict]:
    p = D / name
    if not p.exists():
        raise FileNotFoundError(f"Missing {p}. Run: python scripts/fetch_drift.py (see docs/NEEDS.md)")
    rd = csv.DictReader(io.StringIO(p.read_bytes().decode("cp1252", errors="replace")))
    return [r for _, r in zip(range(n), rd, strict=False)]


def _mut_scale(rows, col, f):
    return [{**r, col: str(Decimal(r[col]) * Decimal(f))} for r in rows]


def _mut_rename(rows, a, b):
    return [{(b if k == a else k): v for k, v in r.items()} for r in rows]


def _mut_nest(rows, col):
    return [{**r, col: json.dumps({"value": r[col], "ccy": "USD"})} for r in rows]


def _mut_enum(rows, col, mp):
    return [{**r, col: mp.get(r[col], r[col])} for r in rows]


def _mut_year(rows):
    return [{**r, "FISCAL_YEAR": f"FY{int(float(r['FISCAL_YEAR']))}"} for r in rows]


def _mut_date_dmy(rows, col):
    return [{**r, col: f"{r[col][8:10]}/{r[col][5:7]}/{r[col][0:4]}"} for r in rows]


def real_events() -> list[Event]:
    q2, q3, q4 = (load_real(f"ledger_fy24_qtr{n}.csv") for n in (2, 3, 4))
    q25 = load_real("ledger_fy25_qtr1.csv")
    return [
        Event("OKGL-E1", "ok_gl", "real_historical", "learn", True, q4, None, "FY24Q3->Q4 column renames, added/dropped columns, number formatting"),
        Event("OKGL-E2", "ok_gl", "real_historical", "heldout", False, q25, None, "FY25Q1 revert to the earlier layout: must not alarm"),
        Event("OKGL-CLEAN-Q2", "ok_gl", "real_historical", "learn", False, q2, None, "known-good"),
        Event("OKGL-CLEAN-Q3", "ok_gl", "real_historical", "learn", False, q3, None, "known-good"),
    ]


def injected_ok_gl() -> list[Event]:
    q2, q3 = load_real("ledger_fy24_qtr2.csv"), load_real("ledger_fy24_qtr3.csv")
    a, m = "POSTED_TOTAL_AMT", {"ACTUALS": "A", "BUDGET": "B"}
    spec = [("learn", q2, "I-L1", "amounts reported in cents (x100)", lambda r: _mut_scale(r, a, "100")),
            ("learn", q2, "I-L2", "column renamed ACCOUNT->ACCT_NO", lambda r: _mut_rename(r, "ACCOUNT", "ACCT_NO")),
            ("heldout", q3, "I-H1", "amounts in thousands (x0.001)", lambda r: _mut_scale(r, a, "0.001")),
            ("heldout", q3, "I-H2", "amount nested into a JSON object", lambda r: _mut_nest(r, a)),
            ("heldout", q3, "I-H3", "ledger enum recoded (ACTUALS->A)", lambda r: _mut_enum(r, "LEDGER", m)),
            ("heldout", q3, "I-H4", "fiscal year now 'FY2024' text", _mut_year),
            ("heldout", q3, "I-H5", "SUBTLE: amounts x10 (below the x20 detection factor; a known limitation)", lambda r: _mut_scale(r, a, "10")),
            ("heldout", q3, "I-H6", "key column renamed AGENCYNAME->agency", lambda r: _mut_rename(r, "AGENCYNAME", "agency"))]
    ledger_vals = {r["LEDGER"] for r in q3}
    out = []
    for split, base, eid, note, fn in spec:
        if eid == "I-H3" and not (ledger_vals & set(m)):
            continue  # the enum mutation only applies if those values occur in the real rows
        out.append(Event(eid, "ok_gl", "injected", split, True, fn(base), base, note))
    return out


def injected_bank_feed(syn_dir: Path) -> list[Event]:
    """Whole UNSEEN source: the synthetic company's bank statement (product data) with injected format changes. Held out entirely."""
    rows = list(csv.DictReader(io.StringIO((syn_dir / "bank_statement.csv").read_text(encoding="utf-8"))))
    return [Event("BANK-H1", "bank_feed", "injected", "heldout", True, _mut_scale(rows, "amount", "100"), rows, "amounts in cents"),
            Event("BANK-H2", "bank_feed", "injected", "heldout", True, _mut_date_dmy(rows, "date"), rows, "ISO dates -> DD/MM/YYYY"),
            Event("BANK-H3", "bank_feed", "injected", "heldout", True, _mut_rename(rows, "amount", "betrag"), rows, "column renamed amount->betrag")]


def bank_clean(syn_dir: Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO((syn_dir / "bank_statement.csv").read_text(encoding="utf-8"))))
