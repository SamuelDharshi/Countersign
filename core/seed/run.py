"""python -m core.seed.run --seed 42 --year 2024 --month 6   (needs DATABASE_URL, network for FX, data/raw/ok_gl)"""
from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from core.config import validate_or_exit
from core.db.models import Account, Company, Vendor
from core.db.session import session_scope
from core.ingest.parsers import normalize_name
from core.ingest.service import ingest_path
from core.seed import synthetic_company as sc
from core.tools.fx import get_rate

LEDGER = Path("data/raw/ok_gl/ledger_fy24_qtr4.csv")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--month", type=int, default=6)
    a = ap.parse_args()
    validate_or_exit(("core",))
    if not LEDGER.exists():
        raise SystemExit(f"Missing dataset {LEDGER}. Run: python scripts/fetch_data.py (see docs/NEEDS.md)")
    out = Path("data/synthetic") / f"seed{a.seed}" / f"{a.year}-{a.month:02d}"
    with session_scope() as s:
        def fx(base: str, quote: str, on: date) -> Decimal:
            return get_rate(s, base, quote, on).rate
        man = sc.generate_month(out, LEDGER, a.seed, a.year, a.month, fx)
        co = s.execute(select(Company).where(Company.name == sc.COMPANY_NAME)).scalar_one_or_none()
        if co is None:
            co = Company(name=sc.COMPANY_NAME, base_currency="USD", is_synthetic=True,
                         notes="SYNTHETIC company. Chart of accounts from the State of Oklahoma public GL; all vendors/documents fictional.")
            s.add(co)
            s.flush()
            for acc in man["chart"]:
                s.add(Account(company_id=co.id, code=acc.code, name=acc.name, type=sc.type_from_code(acc.code), source_kind="system"))
            for v in man["vendors"]:
                s.add(Vendor(company_id=co.id, name=v.name, name_norm=normalize_name(v.name), email_domain=v.email_domain,
                             currency=v.currency, bank_account=v.bank_account, approval_limit=v.approval_limit, source_kind="system"))
            s.flush()
        have = set(s.scalars(select(Account.code).where(Account.company_id == co.id)))
        for acc in man["chart"]:
            if acc.code not in have:
                s.add(Account(company_id=co.id, code=acc.code, name=acc.name, type=sc.type_from_code(acc.code), source_kind="system"))
        s.flush()
        order = ["po_orders.csv", "bank_statement.csv", "payroll_run.csv"]
        files = [out / f for f in order] + sorted((out / "invoices").glob("*.pdf"))
        for p in files:
            r = ingest_path(s, co, p)
            print(f"{'dup ' if r.duplicate else 'ok  '} {p.name}: {r.rows} rows")


if __name__ == "__main__":
    main()
