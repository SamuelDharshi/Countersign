"""SYNTHETIC COMPANY (product data, not real): "Meridian Components Ltd (SYNTHETIC)".

Built on a real public ledger: the chart of accounts, account types and relative spend weights come from the
State of Oklahoma general ledger (data/raw/ok_gl). Vendors, POs, invoices, bank lines and payroll are generated
deterministically from a seed and are fictional. Everything is labelled synthetic in the DB (companies.is_synthetic).
Generated files go through the SAME parsers/ingestion as any customer upload.
"""
from __future__ import annotations

import csv
import io
import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

COMPANY_NAME = "Meridian Components Ltd (SYNTHETIC)"
_A = ["Northwind", "Bluepeak", "Ironbridge", "Cedar", "Lumen", "Harbor", "Vertex", "Granite", "Orchid", "Summit",
      "Keystone", "Aurora", "Falcon", "Maple", "Quartz", "Redwood", "Silverline", "Tidewater", "Union", "Westfield"]
_B = ["Logistics", "Office Supplies", "Cloud Services", "Maintenance", "Consulting", "Packaging", "Print Works",
      "Staffing", "Utilities", "Software", "Catering", "Freight"]
_SUFFIX = ["Ltd", "LLC", "GmbH", "Inc"]
CURRENCIES = ["USD", "USD", "USD", "EUR", "GBP"]


def type_from_code(code: str) -> str:
    """ASSUMPTION (documented): Oklahoma's PeopleSoft chart is classified by leading digit."""
    return {"1": "asset", "2": "liability", "3": "equity", "4": "revenue"}.get(code[:1], "expense")


@dataclass
class LedgerAccount:
    code: str
    name: str
    total: Decimal


def load_ledger_accounts(path: Path) -> list[LedgerAccount]:
    agg: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    with open(path, encoding="cp1252", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            code, name = r["ACCOUNT"].strip(), r["ACCTDESCR"].strip()
            try:
                agg[(code, name)] += Decimal(r["SUM(L.POSTED_TOTAL_AMT)"])
            except InvalidOperation:
                agg.setdefault((code, name), Decimal(0))  # blank amount in the public file: keep account, add nothing
    return [LedgerAccount(c, n, t) for (c, n), t in sorted(agg.items())]


def pick_chart(accts: list[LedgerAccount], n_expense: int = 30) -> list[LedgerAccount]:
    assets = [a for a in accts if type_from_code(a.code) == "asset"][:5]
    liabs = [a for a in accts if type_from_code(a.code) == "liability"][:5]
    exp = sorted((a for a in accts if type_from_code(a.code) == "expense" and a.total > 0), key=lambda a: -a.total)[:n_expense]
    rev = [a for a in accts if type_from_code(a.code) == "revenue"][:3]
    if not liabs:  # the real Oklahoma ledger has no liability accounts (codes start 1/4/5/6 only); documented in docs/ARCHITECTURE.md
        liabs = [LedgerAccount("201000", "Accounts Payable (SYNTHETIC - not in the source ledger)", Decimal(0))]
    return assets + liabs + rev + exp


@dataclass
class SynVendor:
    name: str
    currency: str
    bank_account: str
    email_domain: str
    approval_limit: Decimal
    expense_code: str


def make_vendors(rng: random.Random, expense: list[LedgerAccount], n: int = 12) -> list[SynVendor]:
    names: set[str] = set()
    out: list[SynVendor] = []
    weights = [float(a.total) for a in expense]
    while len(out) < n:
        nm = f"{rng.choice(_A)} {rng.choice(_B)} {rng.choice(_SUFFIX)}"
        if nm in names:
            continue
        names.add(nm)
        cur = rng.choice(CURRENCIES)
        cc = {"USD": "US", "EUR": "DE", "GBP": "GB"}[cur]
        acct = f"{cc}{rng.randint(10, 99)}SYNB{rng.randint(10**9, 10**10 - 1)}"
        dom = nm.split()[0].lower() + nm.split()[1].lower() + ".example"
        out.append(SynVendor(nm, cur, acct, dom, Decimal(rng.choice([5000, 10000, 25000])),
                             rng.choices(expense, weights)[0].code))
    return out


def _pdf(lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)  # invariant => byte-identical output for the same input
    y = 800
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 18
    c.save()
    return buf.getvalue()


def generate_month(root: Path, ledger_path: Path, seed: int, year: int, month: int,
                   fx_rate: Callable[[str, str, date], Decimal]) -> dict:
    """Write one month of documents under root/. Returns a manifest incl. vendor master for seeding."""
    rng = random.Random(seed)
    chart = pick_chart(load_ledger_accounts(ledger_path))
    expense = [a for a in chart if type_from_code(a.code) == "expense"]
    vendors = make_vendors(rng, expense)
    root.mkdir(parents=True, exist_ok=True)
    (root / "invoices").mkdir(exist_ok=True)
    pos, bank, n_inv = [], [], 0
    for vi, v in enumerate(vendors):
        for k in range(rng.randint(1, 3)):
            n_inv += 1
            po_no, inv_no = f"PO-{year}{month:02d}-{n_inv:04d}", f"INV-{vi + 1:02d}{k + 1}-{rng.randint(1000, 9999)}"
            po_date = date(year, month, rng.randint(1, 10))
            inv_date = po_date + timedelta(days=rng.randint(3, 15))
            qty, price = rng.randint(1, 40), Decimal(rng.randint(500, 40000)) / 100
            total = (qty * price).quantize(Decimal("0.01"))
            pos.append([po_no, v.name, po_date.isoformat(), v.currency, f"Services {n_inv}", qty, price])
            (root / "invoices" / f"{inv_no}.pdf").write_bytes(_pdf([
                f"From: {v.name}", f"Invoice No: {inv_no}", f"Invoice Date: {inv_date.isoformat()}",
                f"Due Date: {(inv_date + timedelta(days=30)).isoformat()}", f"PO Number: {po_no}",
                f"Currency: {v.currency}", f"Bank Account: {v.bank_account}", f"Total Due: {v.currency} {total:,.2f}"]))
            if rng.random() < 0.8:  # paid within the month; the rest stays open for accruals
                pay = min(inv_date + timedelta(days=rng.randint(5, 14)), date(year, month, 28))
                amt = total if v.currency == "USD" else (total * fx_rate(v.currency, "USD", pay)).quantize(Decimal("0.01"))
                bank.append([pay.isoformat(), f"PAYMENT {v.name} {inv_no}", f"-{amt}", "USD", inv_no])
    bank.sort()
    for name, header, rows in (("po_orders.csv", ["po_number", "vendor", "po_date", "currency", "description", "quantity", "unit_price"], pos),
                               ("bank_statement.csv", ["date", "description", "amount", "currency", "reference"], bank)):
        with open(root / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    with open(root / "payroll_run.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["employee_id", "employee_name", "period", "gross", "tax", "net", "currency", "iban"])
        for i in range(1, 9):
            g = Decimal(rng.randint(3000, 9000))
            t = (g * Decimal("0.2")).quantize(Decimal("0.01"))
            w.writerow([f"E{i:03d}", f"Employee {i} (synthetic)", f"{year}-{month:02d}", g, t, g - t, "USD", f"US00SYNE{i:09d}"])
    return {"company": COMPANY_NAME, "synthetic": True, "seed": seed, "month": f"{year}-{month:02d}", "chart": chart,
            "vendors": vendors}


def fresh_invoice_pdf(vendor_name: str, number: str, when: date, total: Decimal, currency: str, bank_account: str, po_number: str) -> bytes:
    """One synthetic invoice PDF (same layout as generate_month) so demos/tests can introduce a new invoice through the real ingestion path."""
    return _pdf([f"From: {vendor_name}", f"Invoice No: {number}", f"Invoice Date: {when.isoformat()}", f"Due Date: {(when + timedelta(days=30)).isoformat()}",
                 f"PO Number: {po_number}", f"Currency: {currency}", f"Bank Account: {bank_account}", f"Total Due: {currency} {total:,.2f}"])
