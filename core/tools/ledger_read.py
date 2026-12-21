"""Read-only, typed tools for agents (least privilege: SELECT only; the isolation test forbids ledger writes here)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import (
    Account,
    BankLine,
    Invoice,
    JournalEntry,
    JournalLine,
    Payment,
    PurchaseOrder,
    Vendor,
    VendorEmail,
)
from core.ingest.parsers import normalize_name


@dataclass(frozen=True)
class MatchCandidate:
    bank_line_id: str
    invoice_id: str
    po_id: str | None
    score: float
    name_score: float
    amount_delta: Decimal
    fx_rate_used: Decimal | None
    evidence: dict


def accounts_by_type(s: Session, company_id: str, typ: str) -> list[Account]:
    return list(s.scalars(select(Account).where(Account.company_id == company_id, Account.type == typ).order_by(Account.code)))


def period_bounds(period: str) -> tuple[date, date]:
    y, m = map(int, period.split("-"))
    start = date(y, m, 1)
    end = (date(y + (m == 12), (m % 12) + 1, 1)) - timedelta(days=1)
    return start, end


def invoices_in_period(s: Session, company_id: str, period: str) -> list[Invoice]:
    a, b = period_bounds(period)
    return list(s.scalars(select(Invoice).where(Invoice.company_id == company_id, Invoice.invoice_date.between(a, b)).order_by(Invoice.invoice_date)))


def bank_lines_in_period(s: Session, company_id: str, period: str) -> list[BankLine]:
    a, b = period_bounds(period)
    return list(s.scalars(select(BankLine).where(BankLine.company_id == company_id, BankLine.posted_date.between(a, b))))


def po_for_invoice(s: Session, inv: Invoice) -> PurchaseOrder | None:
    if not inv.po_number:
        return None
    return s.execute(select(PurchaseOrder).where(PurchaseOrder.company_id == inv.company_id, PurchaseOrder.po_number == inv.po_number)).scalar_one_or_none()


def vendor_for_invoice(s: Session, inv: Invoice) -> Vendor | None:
    return s.get(Vendor, inv.vendor_id) if inv.vendor_id else None


def fuzzy_match_bank_to_invoice(line: BankLine, inv: Invoice, rate_to_line_ccy: Decimal | None, tol: Decimal = Decimal("0.02")) -> MatchCandidate | None:
    """Deterministic scorer. Bank line is an outflow; compare |amount| to the invoice total (FX-converted if currencies differ)."""
    name_hit = max(fuzz.partial_ratio(normalize_name(inv.vendor_name_raw), normalize_name(line.description)),
                   100 if inv.invoice_number in line.description else 0)
    expected = inv.total if inv.currency == line.currency else (inv.total * rate_to_line_ccy if rate_to_line_ccy else None)
    if expected is None:
        return None
    delta = abs(abs(line.amount) - expected)
    rel = delta / expected if expected else Decimal(1)
    if rel > tol or name_hit < 70:
        return None
    score = float(name_hit) / 100 * (1 - float(rel))
    return MatchCandidate(line.id, inv.id, None, score, float(name_hit), delta, rate_to_line_ccy,
                          {"bank_description": line.description, "invoice_number": inv.invoice_number, "expected": str(expected),
                           "relative_delta": str(rel)})


def vendor_emails(s: Session, company_id: str) -> list[VendorEmail]:
    return list(s.scalars(select(VendorEmail).where(VendorEmail.company_id == company_id).order_by(VendorEmail.sent_at)))


def posted_lines_by_account(s: Session, company_id: str, a: date, b: date) -> dict[str, tuple[Decimal, list[str]]]:
    out: dict[str, tuple[Decimal, list[str]]] = {}
    q = select(JournalLine, JournalEntry.id).join(JournalEntry).where(
        JournalEntry.company_id == company_id, JournalEntry.status == "posted", JournalEntry.entry_date.between(a, b))
    for ln, eid in s.execute(q):
        tot, ids = out.get(ln.account_code, (Decimal(0), []))
        out[ln.account_code] = (tot + ln.debit - ln.credit, ids + [eid])
    return out


def existing_payments(s: Session, company_id: str) -> list[Payment]:
    return list(s.scalars(select(Payment).where(Payment.company_id == company_id)))
