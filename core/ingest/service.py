"""Ingestion: parse -> normalized rows, each with source_doc_id + source_kind. Idempotent per (company, sha256)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import (
    BankLine,
    Company,
    Invoice,
    PayrollLine,
    PurchaseOrder,
    SourceDocument,
    Vendor,
    VendorEmail,
)
from core.ingest import parsers as P


@dataclass
class IngestResult:
    source_doc_id: str
    kind: str
    rows: int
    duplicate: bool


def _register(s: Session, company: Company, kind: str, source_kind: str, filename: str, data: bytes) -> tuple[SourceDocument, bool]:
    sha = hashlib.sha256(data).hexdigest()
    existing = s.execute(select(SourceDocument).where(SourceDocument.company_id == company.id,
                                                      SourceDocument.sha256 == sha)).scalar_one_or_none()
    if existing:
        return existing, True
    doc = SourceDocument(company_id=company.id, kind=kind, source_kind=source_kind, filename=filename, sha256=sha,
                         size_bytes=len(data), content=data)
    s.add(doc)
    s.flush()
    return doc, False


def find_vendor(s: Session, company_id: str, raw_name: str) -> Vendor | None:
    return s.execute(select(Vendor).where(Vendor.company_id == company_id,
                                          Vendor.name_norm == P.normalize_name(raw_name))).scalar_one_or_none()


def ingest_bank_csv(s: Session, company: Company, filename: str, data: bytes, bank_account: str = "") -> IngestResult:
    doc, dup = _register(s, company, "bank_csv", "document", filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    recs = P.parse_bank_csv(data, default_currency=company.base_currency, bank_account=bank_account)
    return _store_bank(s, company, doc, recs)


def ingest_bank_ofx(s: Session, company: Company, filename: str, data: bytes) -> IngestResult:
    doc, dup = _register(s, company, "bank_ofx", "document", filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    return _store_bank(s, company, doc, P.parse_bank_ofx(data, default_currency=company.base_currency))


def _store_bank(s: Session, company: Company, doc: SourceDocument, recs: list[P.BankRecord]) -> IngestResult:
    for r in recs:
        s.add(BankLine(company_id=company.id, source_doc_id=doc.id, source_kind="document", bank_account=r.bank_account,
                       posted_date=r.posted_date, description=r.description, amount=r.amount, currency=r.currency,
                       reference=r.reference, external_id=r.external_id, row_hash=r.row_hash))
    s.flush()
    return IngestResult(doc.id, doc.kind, len(recs), False)


def ingest_payroll_csv(s: Session, company: Company, filename: str, data: bytes) -> IngestResult:
    doc, dup = _register(s, company, "payroll_csv", "document", filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    recs = P.parse_payroll_csv(data, default_currency=company.base_currency)
    for r in recs:
        s.add(PayrollLine(company_id=company.id, source_doc_id=doc.id, source_kind="document", employee_id=r.employee_id,
                          employee_name=r.employee_name, period=r.period, gross=r.gross, tax=r.tax, net=r.net,
                          currency=r.currency, bank_account=r.bank_account))
    s.flush()
    return IngestResult(doc.id, doc.kind, len(recs), False)


def ingest_po_csv(s: Session, company: Company, filename: str, data: bytes) -> IngestResult:
    doc, dup = _register(s, company, "po", "document", filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    recs = P.parse_po_csv(data, default_currency=company.base_currency)
    for r in recs:
        v = find_vendor(s, company.id, r.vendor_name)
        s.add(PurchaseOrder(company_id=company.id, source_doc_id=doc.id, source_kind="document", po_number=r.po_number,
                            vendor_id=v.id if v else None, vendor_name_raw=r.vendor_name, po_date=r.po_date, currency=r.currency,
                            total=r.total, lines=[{"description": ln.description, "quantity": str(ln.quantity),
                                                   "unit_price": str(ln.unit_price)} for ln in r.lines]))
    s.flush()
    return IngestResult(doc.id, doc.kind, len(recs), False)


def ingest_invoice_pdf(s: Session, company: Company, filename: str, data: bytes, source_kind: str = "document") -> IngestResult:
    doc, dup = _register(s, company, "invoice_pdf", source_kind, filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    r = P.parse_invoice_pdf(data)
    v = find_vendor(s, company.id, r.vendor_name)
    s.add(Invoice(company_id=company.id, source_doc_id=doc.id, source_kind=source_kind, vendor_id=v.id if v else None,
                  vendor_name_raw=r.vendor_name, invoice_number=r.invoice_number, invoice_date=r.invoice_date,
                  due_date=r.due_date, currency=r.currency, total=r.total, po_number=r.po_number,
                  bank_account_raw=r.bank_account, extraction=r.extraction))
    s.flush()
    return IngestResult(doc.id, doc.kind, 1, False)


def ingest_eml(s: Session, company: Company, filename: str, data: bytes) -> IngestResult:
    doc, dup = _register(s, company, "vendor_email", "email", filename, data)
    if dup:
        return IngestResult(doc.id, doc.kind, 0, True)
    r = P.parse_eml(data)
    domain = r.from_addr.split("@")[-1]
    v = s.execute(select(Vendor).where(Vendor.company_id == company.id, Vendor.email_domain == domain)).scalars().first()
    s.add(VendorEmail(company_id=company.id, source_doc_id=doc.id, source_kind="email", message_id=r.message_id,
                      from_addr=r.from_addr, reply_to=r.reply_to, to_addr=r.to_addr, subject=r.subject, sent_at=r.sent_at,
                      body_text=r.body_text, headers=r.headers, attachments=r.attachments, vendor_id=v.id if v else None))
    s.flush()
    return IngestResult(doc.id, doc.kind, 1, False)


def ingest_path(s: Session, company: Company, path: Path) -> IngestResult:
    """Dispatch by extension/name. Unknown types raise instead of being guessed."""
    data, name, ext = path.read_bytes(), path.name, path.suffix.lower()
    low = name.lower()
    if ext == ".eml":
        return ingest_eml(s, company, name, data)
    if ext == ".pdf":
        return ingest_invoice_pdf(s, company, name, data)
    if ext in (".ofx", ".qfx"):
        return ingest_bank_ofx(s, company, name, data)
    if ext == ".csv" and "bank" in low:
        return ingest_bank_csv(s, company, name, data)
    if ext == ".csv" and "payroll" in low:
        return ingest_payroll_csv(s, company, name, data)
    if ext == ".csv" and ("po" in low.split("_")[0] or "purchase" in low):
        return ingest_po_csv(s, company, name, data)
    raise P.ParseError(name, ["unrecognised file type; name must contain bank/payroll/po/purchase or use .pdf/.eml/.ofx"])
