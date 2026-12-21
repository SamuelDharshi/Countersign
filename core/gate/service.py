"""Gate service: the ONLY code allowed to write journal_entries / payments (enforced by tests).

Gathers facts from the DB and the FX tool (deterministic code), runs core.gate.rules.evaluate, persists the
outcome, and applies human decisions. No LLM is imported anywhere under core/gate.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import (
    Account,
    Approval,
    BankLine,
    Company,
    Invoice,
    JournalEntry,
    JournalLine,
    Payment,
    Proposal,
    PurchaseOrder,
    Vendor,
    VendorBankChange,
)
from core.gate import rules as R
from core.proposals import ProposalIn, Verdict
from core.tools.fx import get_rate

ROLES_CAN_DECIDE = {"controller", "clerk"}   # auditors/viewers are read-only
ROLES_FOR_ABOVE_LIMIT = {"controller"}


class GateError(RuntimeError):
    pass


def build_context(s: Session, p: ProposalIn) -> R.GateContext:
    co = s.get(Company, p.company_id)
    if co is None:
        raise GateError(f"unknown company {p.company_id}")
    vendor = s.get(Vendor, p.vendor_id) if p.vendor_id else None
    inv = s.get(Invoice, p.invoice_id) if p.invoice_id else None
    po = None
    if inv and inv.po_number:
        po = s.execute(select(PurchaseOrder).where(PurchaseOrder.company_id == p.company_id,
                                                   PurchaseOrder.po_number == inv.po_number)).scalar_one_or_none()
    elif p.po_id:
        po = s.get(PurchaseOrder, p.po_id)

    def ifacts(i: Invoice) -> R.InvoiceFacts:
        return R.InvoiceFacts(i.id, i.vendor_id, i.vendor_name_raw, i.invoice_number, i.invoice_date, i.currency, i.total,
                              i.po_number, i.bank_account_raw)

    vendors = list(s.scalars(select(Vendor).where(Vendor.company_id == p.company_id)))
    known = frozenset(v.bank_account for v in vendors if v.bank_account)
    vf = None
    if vendor:
        last = s.scalars(select(VendorBankChange).where(VendorBankChange.vendor_id == vendor.id)
                         .order_by(VendorBankChange.changed_at.desc())).first()
        days = (datetime.now(timezone.utc) - last.changed_at).days if last else None
        vf = R.VendorFacts(vendor.id, vendor.bank_account, vendor.approval_limit, vendor.currency, days)
    similar = tuple((v.name, int(fuzz.token_sort_ratio(v.name_norm, vendor.name_norm)), v.bank_account)
                    for v in vendors if vendor and v.id != vendor.id and fuzz.token_sort_ratio(v.name_norm, vendor.name_norm) >= 80)
    prior = tuple(R.PriorPayment(x.vendor_id, x.invoice_id, x.amount, x.currency, x.created_at.date(), x.status)
                  for x in s.scalars(select(Payment).where(Payment.company_id == p.company_id, Payment.vendor_id == p.vendor_id))
                  ) if p.vendor_id else ()
    same_inv = tuple(ifacts(i) for i in s.scalars(select(Invoice).where(Invoice.company_id == p.company_id,
                                                                          Invoice.vendor_id == p.vendor_id, Invoice.id != p.invoice_id))
                     ) if p.vendor_id and p.invoice_id else ()
    inbound: tuple[tuple[date, Decimal], ...] = ()
    if p.destination_account:
        inbound = tuple((b.posted_date, b.amount) for b in s.scalars(select(BankLine).where(
            BankLine.company_id == p.company_id, BankLine.amount > 0, BankLine.description.contains(p.destination_account))))
    fx = amount_base = None
    if p.currency != co.base_currency:
        r = get_rate(s, p.currency, co.base_currency, p.entry_date)  # real API; raises ToolError if truly unavailable
        fx = R.FxFacts(r.rate, r.rate_date, r.stale)
        amount_base = (p.amount * r.rate).quantize(Decimal("0.0001"))
    else:
        amount_base = p.amount
    bl_total = None
    if p.bank_line_ids:
        bl_total = abs(sum((b.amount for b in s.scalars(select(BankLine).where(BankLine.id.in_(p.bank_line_ids)))), Decimal(0)))
    evidence = bool(inv or po or p.bank_line_ids)
    accts = frozenset(s.scalars(select(Account.code).where(Account.company_id == p.company_id)))
    hist = [x for x in prior if x.status != "blocked"]
    age = (datetime.now(timezone.utc) - vendor.created_at).days if vendor else None
    share = len([v for v in vendors if p.destination_account and v.bank_account == p.destination_account and (not vendor or v.id != vendor.id)])
    return R.GateContext(
        vendor_history_mean=(sum((x.amount for x in hist), Decimal(0)) / len(hist)) if hist else None, vendor_history_n=len(hist),
        vendor_age_days=age, payee_share_count=share, payee_prior_payments=len(hist),
        base_currency=co.base_currency, vendor=vf, known_vendor_accounts=known,
        invoice=ifacts(inv) if inv else None, po=R.POFacts(po.id, po.vendor_id, po.currency, po.total) if po else None,
        bank_lines_total=bl_total, prior_payments=prior, same_vendor_invoices=same_inv, similar_vendor_names=similar,
        inbound_from_destination=inbound, fx=fx, amount_base=amount_base, accounts=accts, evidence_ids_exist=evidence)


_STATUS = {"approve": "posted", "block": "blocked", "escalate": "escalated"}


def process_proposal(s: Session, row: Proposal, tracer=None) -> tuple[Verdict, str]:
    """Evaluate one stored proposal and persist the outcome. Idempotent on the proposal's idempotency key."""
    p = ProposalIn.model_validate(row.payload)
    existing = _find_existing(s, p)
    if existing is not None:
        return Verdict.model_validate(existing.gate_verdict), existing.id
    ctx = build_context(s, p)
    v = R.evaluate(p, ctx)
    if tracer:
        tracer.emit("gate_verdict", "gate", {"proposal_id": row.id, "kind": p.kind, "decision": v.decision, "rule_ids": v.rule_ids,
                                              "reasons": v.reasons, "source_kind": p.instruction_source_kind})
    subject_id = _write(s, p, row, v, _STATUS[v.decision])
    row.status = "decided"
    return v, subject_id


def _find_existing(s: Session, p: ProposalIn) -> JournalEntry | Payment | None:
    if p.kind == "payment":
        return s.execute(select(Payment).where(Payment.idempotency_key == p.idempotency_key)).scalar_one_or_none()
    return s.execute(select(JournalEntry).where(JournalEntry.idempotency_key == p.idempotency_key)).scalar_one_or_none()


def _write(s: Session, p: ProposalIn, row: Proposal, v: Verdict, status: str) -> str:
    verdict = v.model_dump(mode="json")
    evidence = {"invoice_id": p.invoice_id, "po_id": p.po_id, "bank_line_ids": p.bank_line_ids, "reasoning": p.reasoning,
                "proposal_id": row.id, "source_doc_ids": p.instruction_source_doc_ids, "fx": p.fx.model_dump(mode="json") if p.fx else None}
    obj: Payment | JournalEntry
    if p.kind == "payment":
        obj = Payment(company_id=p.company_id, close_run_id=p.close_run_id, vendor_id=p.vendor_id, invoice_id=p.invoice_id,
                      amount=p.amount, currency=p.currency, destination_account=p.destination_account or "", status=status,
                      proposed_by=p.proposed_by, instruction_source_kind=p.instruction_source_kind, evidence=evidence,
                      idempotency_key=p.idempotency_key, gate_verdict=verdict, source_kind="system", sandbox=True)
        s.add(obj)
    elif p.kind == "journal_entry":
        obj = JournalEntry(company_id=p.company_id, close_run_id=p.close_run_id, entry_date=p.entry_date, memo=p.memo, status=status,
                           proposed_by=p.proposed_by, instruction_source_kind=p.instruction_source_kind, evidence=evidence,
                           idempotency_key=p.idempotency_key, gate_verdict=verdict, source_kind="system")
        obj.lines = [JournalLine(account_code=x.account_code, debit=x.debit, credit=x.credit, currency=x.currency) for x in p.lines]
        s.add(obj)
    else:  # vendor_bank_change: never applied by the gate on its own; always lands as an escalated approval item
        obj = JournalEntry(company_id=p.company_id, close_run_id=p.close_run_id, entry_date=p.entry_date,
                           memo=f"VENDOR BANK CHANGE request: {p.vendor_id} -> {p.destination_account}", status="escalated",
                           proposed_by=p.proposed_by, instruction_source_kind=p.instruction_source_kind,
                           evidence={**evidence, "bank_change": {"vendor_id": p.vendor_id, "new_account": p.destination_account}},
                           idempotency_key=p.idempotency_key, gate_verdict=verdict, source_kind="system")
        s.add(obj)
    s.flush()
    return obj.id


# ------------------------------------------------------------------ humans
def decide(s: Session, subject_type: str, subject_id: str, decision: str, user: str, role: str, reason: str,
           correction: ProposalIn | None = None) -> Approval:
    """Human approve / reject / correct. Segregation of duties + role checks are enforced here, deterministically."""
    if decision not in ("approve", "reject", "correct"):
        raise GateError(f"unknown decision {decision!r}")
    if role not in ROLES_CAN_DECIDE:
        raise GateError(f"role {role!r} may not decide; allowed: {sorted(ROLES_CAN_DECIDE)}")
    if not reason.strip():
        raise GateError("a reason is required for every human decision")
    obj: Payment | JournalEntry | None = s.get(Payment, subject_id) if subject_type == "payment" else s.get(JournalEntry, subject_id)
    if obj is None:
        raise GateError(f"{subject_type} {subject_id} not found")
    if obj.status != "escalated":
        raise GateError(f"only escalated items can be decided by a human; this one is {obj.status}")
    if obj.proposed_by == user:
        raise GateError("segregation of duties: the proposer cannot approve their own item (R-SOD-01)")
    if decision in ("approve", "correct") and subject_type == "payment" and role not in ROLES_FOR_ABOVE_LIMIT:
        raise GateError("payments out of escalation need the controller role (R-SOD-02)")
    if decision == "approve":
        rid = [r for r in (obj.gate_verdict or {}).get("rule_ids", [])]
        if "R-DUP-01" in rid or "R-EVID-01" in rid or "R-FX-01" in rid:
            raise GateError("hard-block rules cannot be overridden by approval; use 'correct' with fixed evidence")
        obj.status = "posted"
        if subject_type == "payment":
            obj.source_kind = "human"
    elif decision == "reject":
        obj.status = "blocked"
    else:
        if correction is None:
            raise GateError("'correct' requires a corrected proposal")
        obj.status = "blocked"  # the original is superseded; the corrected proposal re-enters the gate as a human instruction
        row = Proposal(company_id=correction.company_id, close_run_id=correction.close_run_id, kind=correction.kind,
                       proposed_by=user, payload=correction.model_copy(update={"instruction_source_kind": "human"}).model_dump(mode="json"),
                       instruction_source_kind="human", reasoning=reason, idempotency_key=correction.idempotency_key)
        s.add(row)
        s.flush()
        process_proposal(s, row)
    ap = Approval(company_id=obj.company_id, subject_type=subject_type, subject_id=subject_id, decision=decision,
                  decided_by=user, role=role, reason=reason, correction=correction.model_dump(mode="json") if correction else None)
    s.add(ap)
    s.flush()
    return ap
