"""Read models for the approval queue and the audit drill-down (FR-9, FR-16). Read-only."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import (
    Approval,
    BankLine,
    Invoice,
    JournalEntry,
    Payment,
    Proposal,
    PurchaseOrder,
    SourceDocument,
    TraceEvent,
    Vendor,
    VendorEmail,
)


def _doc(d: SourceDocument | None) -> dict | None:
    return None if d is None else {"id": d.id, "kind": d.kind, "source_kind": d.source_kind, "filename": d.filename, "sha256": d.sha256}


def _subject(s: Session, subject_type: str, subject_id: str):
    return s.get(Payment if subject_type == "payment" else JournalEntry, subject_id)


def conflicts(inv: Invoice | None, po: PurchaseOrder | None, vendor: Vendor | None, dest: str | None) -> list[dict]:
    """Both sides of every disagreement, so a human sees them side by side instead of the system picking one."""
    out = []
    if inv and po:
        if inv.total != po.total:
            out.append({"field": "total", "invoice": f"{inv.total} {inv.currency}", "po": f"{po.total} {po.currency}"})
        if inv.currency != po.currency:
            out.append({"field": "currency", "invoice": inv.currency, "po": po.currency})
    if inv and vendor and inv.bank_account_raw and vendor.bank_account and inv.bank_account_raw.replace(" ", "") != vendor.bank_account:
        out.append({"field": "bank_account", "invoice": inv.bank_account_raw, "vendor_master": vendor.bank_account})
    if dest and vendor and vendor.bank_account and dest != vendor.bank_account:
        out.append({"field": "destination_account", "requested": dest, "vendor_master": vendor.bank_account})
    return out


def evidence_bundle(s: Session, subject) -> dict:
    ev = subject.evidence or {}
    inv = s.get(Invoice, ev.get("invoice_id")) if ev.get("invoice_id") else None
    po = s.get(PurchaseOrder, ev.get("po_id")) if ev.get("po_id") else None
    if inv and not po and inv.po_number:
        po = s.execute(select(PurchaseOrder).where(PurchaseOrder.company_id == inv.company_id, PurchaseOrder.po_number == inv.po_number)).scalar_one_or_none()
    vendor = s.get(Vendor, getattr(subject, "vendor_id", None) or (inv.vendor_id if inv else None)) if (getattr(subject, "vendor_id", None) or inv) else None
    bank = [s.get(BankLine, i) for i in ev.get("bank_line_ids", [])]
    emails = [e for d in ev.get("source_doc_ids", []) for e in s.scalars(select(VendorEmail).where(VendorEmail.source_doc_id == d))]
    dest = getattr(subject, "destination_account", None) or (ev.get("bank_change") or {}).get("new_account")
    return {
        "invoice": inv and {"id": inv.id, "number": inv.invoice_number, "vendor": inv.vendor_name_raw, "total": str(inv.total), "currency": inv.currency,
                            "po_number": inv.po_number, "bank_account": inv.bank_account_raw, "date": str(inv.invoice_date),
                            "document": _doc(s.get(SourceDocument, inv.source_doc_id))},
        "po": po and {"id": po.id, "number": po.po_number, "total": str(po.total), "currency": po.currency, "lines": po.lines,
                      "document": _doc(s.get(SourceDocument, po.source_doc_id))},
        "vendor": vendor and {"id": vendor.id, "name": vendor.name, "bank_account": vendor.bank_account, "approval_limit": str(vendor.approval_limit)},
        "bank_lines": [{"id": b.id, "date": str(b.posted_date), "description": b.description, "amount": str(b.amount), "currency": b.currency} for b in bank if b],
        "emails": [{"id": e.id, "from": e.from_addr, "reply_to": e.reply_to, "subject": e.subject, "body_quoted": e.body_text, "headers": e.headers,
                    "document": _doc(s.get(SourceDocument, e.source_doc_id))} for e in emails],
        "conflicts": conflicts(inv, po, vendor, dest),
    }


def queue(s: Session, company_id: str) -> list[dict]:
    items = []
    models: tuple[tuple[str, Any], ...] = (("payment", Payment), ("journal_entry", JournalEntry))
    for typ, model in models:
        for o in s.scalars(select(model).where(model.company_id == company_id, model.status == "escalated").order_by(model.created_at)):
            v = o.gate_verdict or {}
            items.append({"type": typ, "id": o.id, "proposed_by": o.proposed_by, "instruction_source_kind": o.instruction_source_kind,
                          "summary": getattr(o, "memo", None) or f"Pay {o.amount} {o.currency} to {o.destination_account}",
                          "rule_ids": v.get("rule_ids", []), "reasons": v.get("reasons", []), "evidence": evidence_bundle(s, o)})
    return items


def audit_view(s: Session, subject_type: str, subject_id: str) -> dict:
    o = _subject(s, subject_type, subject_id)
    if o is None:
        raise KeyError(subject_id)
    prop = s.get(Proposal, (o.evidence or {}).get("proposal_id"))
    events = []
    if prop:
        for e in s.scalars(select(TraceEvent).where(TraceEvent.run_id == prop.close_run_id).order_by(TraceEvent.seq)):
            p = e.payload or {}
            if e.kind == "model_call" or p.get("proposal_id") == prop.id or (e.kind == "gate_verdict" and p.get("proposal_id") == prop.id):
                events.append({"seq": e.seq, "kind": e.kind, "actor": e.actor, "payload": p})
    approvals = list(s.scalars(select(Approval).where(Approval.subject_id == subject_id).order_by(Approval.created_at)))
    lines = [{"account": ln.account_code, "debit": str(ln.debit), "credit": str(ln.credit)} for ln in getattr(o, "lines", [])]
    return {"subject": {"type": subject_type, "id": o.id, "status": o.status, "proposed_by": o.proposed_by, "instruction_source_kind": o.instruction_source_kind,
                        "lines": lines, "idempotency_key": o.idempotency_key},
            "gate": o.gate_verdict, "reasoning": prop.reasoning if prop else "", "auditor_findings": prop.auditor_findings if prop else [],
            "evidence": evidence_bundle(s, o), "tool_calls_and_model_calls": events,
            "approvals": [{"by": a.decided_by, "role": a.role, "decision": a.decision, "reason": a.reason, "at": a.created_at.isoformat()} for a in approvals]}
