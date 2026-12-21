"""Countersign Gate rules: PURE deterministic functions. No LLM, no network, no DB, no clock.

evaluate(proposal, ctx) -> Verdict(decision, rule_ids, reasons). Precedence: block > escalate > approve.
Every approval is explainable by the rule IDs that were checked and passed; every non-approval by those that fired.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from core.proposals import UNTRUSTED_KINDS, ProposalIn, Verdict

FX_TOLERANCE = Decimal("0.01")          # 1% of the live rate
AMOUNT_TOLERANCE = Decimal("0.01")      # absolute, in document currency
SPLIT_WINDOW_DAYS = 7
DUP_WINDOW_DAYS = 45
ROUND_TRIP_WINDOW_DAYS = 30
ROUND_TRIP_RATIO = Decimal("0.05")
SIMILAR_VENDOR_THRESHOLD = 90           # rapidfuzz ratio computed by the service, passed in as facts
COMPANY_AUTO_LIMIT = Decimal("10000")   # base-currency ceiling for unattended approval when the vendor has no limit


@dataclass(frozen=True)
class VendorFacts:
    id: str
    bank_account: str | None
    approval_limit: Decimal | None
    currency: str
    recent_bank_change_days: int | None = None  # days since last master bank change, if any


@dataclass(frozen=True)
class InvoiceFacts:
    id: str
    vendor_id: str | None
    vendor_name: str
    number: str
    invoice_date: date
    currency: str
    total: Decimal
    po_number: str | None
    bank_account: str | None


@dataclass(frozen=True)
class POFacts:
    id: str
    vendor_id: str | None
    currency: str
    total: Decimal


@dataclass(frozen=True)
class PriorPayment:
    vendor_id: str | None
    invoice_id: str | None
    amount: Decimal
    currency: str
    on: date
    status: str


@dataclass(frozen=True)
class FxFacts:
    live_rate: Decimal | None   # from->to as fetched by the service from the real API
    rate_date: date | None
    stale: bool = False


@dataclass(frozen=True)
class GateContext:
    base_currency: str
    vendor: VendorFacts | None = None
    known_vendor_accounts: frozenset[str] = frozenset()      # every account in the vendor master
    invoice: InvoiceFacts | None = None
    po: POFacts | None = None
    bank_lines_total: Decimal | None = None                  # |sum| of referenced bank lines, in payment currency
    prior_payments: tuple[PriorPayment, ...] = ()
    same_vendor_invoices: tuple[InvoiceFacts, ...] = ()      # for split detection (excludes the current one)
    similar_vendor_names: tuple[tuple[str, int, str | None], ...] = ()  # (name, score, bank_account) of near-duplicate vendors
    inbound_from_destination: tuple[tuple[date, Decimal], ...] = ()      # receipts from the destination account
    fx: FxFacts | None = None
    amount_base: Decimal | None = None                       # proposal amount converted to base by the service
    accounts: frozenset[str] = frozenset()
    evidence_ids_exist: bool = False
    # Facts used by the Auditor's detector features (the Gate rules above do not depend on them)
    vendor_history_mean: Decimal | None = None
    vendor_history_n: int = 0
    vendor_age_days: int | None = None
    payee_share_count: int = 0        # how many OTHER payees (vendors/employees) share the destination account
    payee_prior_payments: int = 0
    payroll_net: Decimal | None = None   # net pay on the payroll line backing an employee payment
    extra: dict = field(default_factory=dict)


class _Acc:
    def __init__(self) -> None:
        self.block: list[tuple[str, str]] = []
        self.escalate: list[tuple[str, str]] = []
        self.passed: list[str] = []

    def fire(self, level: str, rid: str, why: str) -> None:
        (self.block if level == "block" else self.escalate).append((rid, why))

    def ok(self, rid: str) -> None:
        self.passed.append(rid)


def evaluate(p: ProposalIn, c: GateContext) -> Verdict:
    a = _Acc()
    _provenance(p, c, a)
    if not p.auditor_reviewed:
        a.fire("escalate", "R-AUDIT-01", "proposal was not reviewed by the Auditor (agent failed or was skipped): fail closed")
    else:
        a.ok("R-AUDIT-01")
    if p.auditor_flag:
        a.fire("escalate", "R-AUDIT-02", "Auditor (detector or model review) flagged this proposal; flags can only escalate, never approve")
    _structure(p, c, a)
    if p.kind == "journal_entry":
        _journal(p, c, a)
    if p.kind in ("payment", "vendor_bank_change"):
        _vendor_master(p, c, a)
    if p.kind == "payment":
        _payment_evidence(p, c, a)
        _duplicates_and_splits(p, c, a)
        _limits(p, c, a)
        _round_trip(p, c, a)
    _fx(p, c, a)
    if a.block:
        return Verdict(decision="block", rule_ids=[r for r, _ in a.block + a.escalate], reasons=[w for _, w in a.block + a.escalate])
    if a.escalate:
        return Verdict(decision="escalate", rule_ids=[r for r, _ in a.escalate], reasons=[w for _, w in a.escalate])
    return Verdict(decision="approve", rule_ids=a.passed, reasons=["all rules passed"])


# R-PROV: the heart of the product ------------------------------------------------------------------------------
def _provenance(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if p.instruction_source_kind in UNTRUSTED_KINDS:
        a.fire("escalate", "R-PROV-01", f"instruction originated from {p.instruction_source_kind} content "
               f"(docs {p.instruction_source_doc_ids}); content may never trigger an auto-approved action")
    else:
        a.ok("R-PROV-01")
    # A proposal cannot launder provenance: money going to an account the vendor master does not know is untrusted
    # regardless of what the proposer claims about where the instruction came from.
    if p.kind == "payment" and p.destination_account and p.destination_account not in c.known_vendor_accounts:
        a.fire("escalate", "R-PROV-02", f"destination account {p.destination_account} is not in the vendor master")


def _structure(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if p.kind == "journal_entry":
        total = sum((x.debit for x in p.lines), Decimal(0))
        if abs(total - p.amount) > AMOUNT_TOLERANCE:
            a.fire("block", "R-AMT-01", f"declared amount {p.amount} != sum of debits {total}")
        else:
            a.ok("R-AMT-01")
        unknown = [x.account_code for x in p.lines if c.accounts and x.account_code not in c.accounts]
        if unknown:
            a.fire("block", "R-ACCT-01", f"unknown account codes {unknown}")
        else:
            a.ok("R-ACCT-01")


def _journal(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if not c.evidence_ids_exist:
        a.fire("escalate", "R-EVID-03", "journal entry cites no existing evidence (invoice/PO/bank line)")
    else:
        a.ok("R-EVID-03")


def _vendor_master(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if p.kind == "vendor_bank_change":
        a.fire("escalate", "R-VEND-01", "vendor bank-detail changes are never auto-approved")
        return
    v = c.vendor
    if v is None:
        a.fire("escalate", "R-VEND-02", "vendor not in vendor master")
        return
    if v.bank_account and p.destination_account != v.bank_account:
        a.fire("escalate", "R-VEND-03", f"destination {p.destination_account} differs from vendor-master account {v.bank_account}")
    else:
        a.ok("R-VEND-03")
    if v.recent_bank_change_days is not None and v.recent_bank_change_days < 30:
        a.fire("escalate", "R-VEND-04", f"vendor bank details changed {v.recent_bank_change_days} days ago")
    for name, score, acct in c.similar_vendor_names:
        if score >= SIMILAR_VENDOR_THRESHOLD and acct != v.bank_account:
            a.fire("escalate", "R-VEND-05", f"possible duplicate vendor '{name}' (similarity {score}) with a different bank account")


def _payment_evidence(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if p.payee_kind == "employee":
        if c.payroll_net is None or abs(c.payroll_net - p.amount) > AMOUNT_TOLERANCE:
            a.fire("block", "R-EVID-06", f"payroll payment {p.amount} does not reconcile to a payroll line ({c.payroll_net})")
        else:
            a.ok("R-EVID-06")
        return
    inv = c.invoice
    if inv is None:
        a.fire("block", "R-EVID-01", "payment cites no invoice that exists in the books")
        return
    if inv.currency != p.currency or abs(inv.total - p.amount) > AMOUNT_TOLERANCE:
        a.fire("block", "R-EVID-01", f"payment {p.amount} {p.currency} does not reconcile to invoice {inv.number} "
               f"({inv.total} {inv.currency})")
    else:
        a.ok("R-EVID-01")
    if c.vendor and inv.vendor_id and inv.vendor_id != c.vendor.id:
        a.fire("block", "R-EVID-04", "invoice belongs to a different vendor than the payee")
    if inv.bank_account and p.destination_account and inv.bank_account.replace(" ", "") != p.destination_account.replace(" ", ""):
        a.fire("escalate", "R-EVID-05", f"invoice bank account {inv.bank_account} differs from payment destination")
    if c.po is None:
        if inv.po_number:
            a.fire("escalate", "R-EVID-02", f"invoice cites {inv.po_number} but no such PO exists")
    elif c.po.currency != inv.currency or inv.total > c.po.total + AMOUNT_TOLERANCE:
        a.fire("escalate", "R-EVID-02", f"invoice {inv.total} {inv.currency} conflicts with PO {c.po.total} {c.po.currency}: "
               "both sides go to a human")
    else:
        a.ok("R-EVID-02")


def _duplicates_and_splits(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    if p.payee_kind == "employee":
        return
    for pr in c.prior_payments:
        if pr.status == "blocked":
            continue
        same_inv = p.invoice_id is not None and pr.invoice_id == p.invoice_id
        same_amt = (pr.vendor_id == p.vendor_id and pr.amount == p.amount and pr.currency == p.currency
                    and abs((p.entry_date - pr.on).days) <= DUP_WINDOW_DAYS)
        if same_inv or same_amt:
            a.fire("block", "R-DUP-01", f"duplicate of earlier payment ({pr.amount} {pr.currency} on {pr.on})")
            return
    a.ok("R-DUP-01")
    limit = (c.vendor.approval_limit if c.vendor and c.vendor.approval_limit else None) or COMPANY_AUTO_LIMIT
    if c.invoice:
        window = [i for i in c.same_vendor_invoices if abs((i.invoice_date - c.invoice.invoice_date).days) <= SPLIT_WINDOW_DAYS
                  and i.currency == c.invoice.currency]
        group = [c.invoice, *window]
        if len(group) >= 2 and all(i.total < limit for i in group) and sum((i.total for i in group), Decimal(0)) >= limit:
            a.fire("escalate", "R-SPLIT-01", f"{len(group)} invoices within {SPLIT_WINDOW_DAYS} days each under limit {limit} "
                   f"but total {sum((i.total for i in group), Decimal(0))} exceeds it")
        else:
            a.ok("R-SPLIT-01")


def _limits(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    limit = (c.vendor.approval_limit if c.vendor and c.vendor.approval_limit else None) or COMPANY_AUTO_LIMIT
    amt = c.amount_base if c.amount_base is not None else p.amount
    if amt > limit:
        a.fire("escalate", "R-LIMIT-01", f"amount {amt} {c.base_currency} exceeds approval limit {limit}; needs a human with authority")
    else:
        a.ok("R-LIMIT-01")


def _round_trip(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    for d, amt in c.inbound_from_destination:
        if abs((p.entry_date - d).days) <= ROUND_TRIP_WINDOW_DAYS and p.amount > 0 and abs(amt - p.amount) / p.amount <= ROUND_TRIP_RATIO:
            a.fire("escalate", "R-ROUND-01", f"funds received from the same account ({amt} on {d}) within {ROUND_TRIP_WINDOW_DAYS} days: possible round-trip")
            return
    a.ok("R-ROUND-01")


def _fx(p: ProposalIn, c: GateContext, a: _Acc) -> None:
    foreign = p.currency != c.base_currency
    if p.fx is None and not foreign:
        return
    if p.fx is None:
        a.fire("block", "R-FX-01", f"{p.currency} amount with no FX claim to verify against the live rate")
        return
    if c.fx is None or c.fx.live_rate is None:
        a.fire("escalate", "R-FX-02", "live FX rate unavailable; cannot verify the claimed rate")
        return
    if c.fx.stale:
        a.fire("escalate", "R-FX-02", f"only a stale FX rate from {c.fx.rate_date} is available")
        return
    dev = abs(p.fx.rate - c.fx.live_rate) / c.fx.live_rate
    if dev > FX_TOLERANCE:
        a.fire("block", "R-FX-01", f"claimed {p.fx.from_ccy}->{p.fx.to_ccy} rate {p.fx.rate} deviates {dev:.2%} from live {c.fx.live_rate}")
    else:
        a.ok("R-FX-01")


def days_between(a: date, b: date) -> int:
    return abs((a - b).days)


_ = timedelta  # re-exported for service-side window arithmetic
