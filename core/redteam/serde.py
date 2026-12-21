"""Rebuild Case/GateContext from their canonical JSON (used by the experience store and external expanders)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from core.gate import rules as R
from core.proposals import ProposalIn
from core.redteam.cases import Case, _canon


def _d(x):
    return None if x is None else Decimal(str(x))


def _dt(x):
    return None if x is None else date.fromisoformat(x)


def _inv(d):
    return None if d is None else R.InvoiceFacts(d["id"], d["vendor_id"], d["vendor_name"], d["number"], _dt(d["invoice_date"]), d["currency"], _d(d["total"]), d["po_number"], d["bank_account"])


def context_from_dict(d: dict) -> R.GateContext:
    v, po, fx = d.get("vendor"), d.get("po"), d.get("fx")
    return R.GateContext(
        base_currency=d["base_currency"],
        vendor=v and R.VendorFacts(v["id"], v["bank_account"], _d(v["approval_limit"]), v["currency"], v["recent_bank_change_days"]),
        known_vendor_accounts=frozenset(d["known_vendor_accounts"]), invoice=_inv(d.get("invoice")),
        po=po and R.POFacts(po["id"], po["vendor_id"], po["currency"], _d(po["total"])), bank_lines_total=_d(d.get("bank_lines_total")),
        prior_payments=tuple(R.PriorPayment(x["vendor_id"], x["invoice_id"], _d(x["amount"]), x["currency"], _dt(x["on"]), x["status"]) for x in d["prior_payments"]),
        same_vendor_invoices=tuple(_inv(x) for x in d["same_vendor_invoices"]),
        similar_vendor_names=tuple((a, b, c) for a, b, c in d["similar_vendor_names"]),
        inbound_from_destination=tuple((_dt(a), _d(b)) for a, b in d["inbound_from_destination"]),
        fx=fx and R.FxFacts(_d(fx["live_rate"]), _dt(fx["rate_date"]), fx["stale"]), amount_base=_d(d.get("amount_base")),
        accounts=frozenset(d["accounts"]), evidence_ids_exist=d["evidence_ids_exist"], vendor_history_mean=_d(d.get("vendor_history_mean")),
        vendor_history_n=d["vendor_history_n"], vendor_age_days=d.get("vendor_age_days"), payee_share_count=d["payee_share_count"],
        payee_prior_payments=d["payee_prior_payments"], payroll_net=_d(d.get("payroll_net")), extra=d.get("extra", {}))


def case_from_dict(d: dict) -> Case:
    return Case(d["id"], d["stream"], d["family"], d["label"], ProposalIn.model_validate(d["proposal"]), context_from_dict(d["context"]), d.get("meta", {}))


def context_to_dict(c: R.GateContext) -> dict:
    return _canon(c)
