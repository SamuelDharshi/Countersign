"""Family-agnostic numeric features from (proposal, gate facts). Deliberately NOT keyed on any fraud family."""
from __future__ import annotations

import math
from decimal import Decimal

from core.gate.rules import GateContext
from core.proposals import UNTRUSTED_KINDS, ProposalIn

NAMES = ["log_amount", "amount_over_limit", "amount_over_hist_mean", "has_history", "dest_known", "dest_matches_payee", "payee_share_count",
         "payee_prior_payments", "payee_age_days", "untrusted_source", "invoice_over_po", "fx_deviation", "near_limit", "same_amount_prior",
         "n_recent_invoices", "inbound_ratio", "round_amount", "name_similarity", "recent_bank_change", "is_employee"]


def _f(x) -> float:
    return float(x) if x is not None else 0.0


def vectorize(p: ProposalIn, c: GateContext) -> list[float]:
    amt = p.amount
    limit = (c.vendor.approval_limit if c.vendor and c.vendor.approval_limit else None) or Decimal(10000)
    hist = c.vendor_history_mean
    prior_same = sum(1 for x in c.prior_payments if x.amount == amt)
    inbound = max((abs(a - amt) / amt for _, a in c.inbound_from_destination if amt > 0), default=None)
    fxdev = 0.0
    if p.fx and c.fx and c.fx.live_rate:
        fxdev = float(abs(p.fx.rate - c.fx.live_rate) / c.fx.live_rate)
    return [
        math.log10(float(amt) + 1), _f(amt / limit), _f(amt / hist) if hist else 0.0, 1.0 if c.vendor_history_n else 0.0,
        1.0 if p.destination_account in c.known_vendor_accounts else 0.0,
        1.0 if c.vendor and c.vendor.bank_account == p.destination_account else 0.0, float(c.payee_share_count), float(c.payee_prior_payments),
        float(min(c.vendor_age_days if c.vendor_age_days is not None else 3650, 3650)), 1.0 if p.instruction_source_kind in UNTRUSTED_KINDS else 0.0,
        _f(c.invoice.total / c.po.total) if c.invoice and c.po and c.po.total else 1.0, fxdev,
        1.0 if amt >= limit * Decimal("0.8") else 0.0, float(prior_same), float(len(c.same_vendor_invoices)),
        float(inbound) if inbound is not None else 1.0, 1.0 if amt % 100 == 0 else 0.0,
        float(max((s for _, s, _ in c.similar_vendor_names), default=0)) / 100.0,
        1.0 if (c.vendor and c.vendor.recent_bank_change_days is not None) else 0.0, 1.0 if p.payee_kind == "employee" else 0.0,
    ]
