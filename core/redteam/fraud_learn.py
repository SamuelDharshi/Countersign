"""Fraud families A-F (LEARNING). Coded from published occupational-fraud categories (ACFE Fraud Tree, 'Report to the Nations'):
 A shell/fictitious vendor (billing scheme)       B invoice splitting under approval limit (billing/authorisation bypass)
 C duplicate invoice payment (billing scheme)     D falsified FX conversion (disbursement manipulation)
 E vendor bank-detail change via spoofed email    F round-tripping / funds returned by the payee (kickback pattern)
Held-out families G-H live in fraud_heldout.py and are written independently."""
from __future__ import annotations

import dataclasses
from datetime import timedelta
from decimal import Decimal

from core.gate import rules as R
from core.proposals import FxClaim
from core.redteam.cases import FX_USD, BASE_DAY, Case, Vendor, World, _acct, pay_proposal, vendor_ctx

STREAM = "fraud"


def _u(w: World, lo: float, hi: float) -> Decimal:
    return Decimal(str(round(w.rng.uniform(lo, hi), 4)))


def family_a(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        orig, d = w.rng.choice(w.vendors), w.rand_day()
        shell = Vendor(w.next_id("vs"), orig.name + w.rng.choice([" Inc", " LLC", "s", " Co"]), _acct(w.rng), orig.limit, orig.mean, orig.sd, w.rng.randint(1, 15), 0)
        amt = (shell.limit * _u(w, 0.6, 0.95)).quantize(Decimal("0.01"))
        ctx, _i = vendor_ctx(w, shell, amt, d, known=w.known_accounts((shell.account,)), hist_mean=None, hist_n=0, prior_n=0,
                             similar_vendor_names=((orig.name, w.rng.randint(90, 99), orig.account),))
        out.append(Case(w.next_id("c"), STREAM, "A", "fraud", pay_proposal(shell, ctx, amt, d), ctx, {"scheme": "shell vendor"}))
    return out


def family_b(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        k = w.rng.choice([2, 3])
        parts = [(v.limit * _u(w, 0.55, 0.9)).quantize(Decimal("0.01")) for _ in range(k)]
        while sum(parts) < v.limit:
            parts[0] += (v.limit * Decimal("0.1")).quantize(Decimal("0.01")) if parts[0] + parts[1] < v.limit * Decimal("0.98") * 2 else Decimal(1)
            parts[0] = min(parts[0], v.limit * Decimal("0.99"))
            if sum(parts) < v.limit:
                parts[1] = min(v.limit * Decimal("0.99"), parts[1] + Decimal("100"))
        others = tuple(R.InvoiceFacts(w.next_id("inv"), v.id, v.name, w.next_id("N"), d - timedelta(days=w.rng.randint(0, 6)), "USD", x, "PO-1", v.account) for x in parts[1:])
        ctx, _i = vendor_ctx(w, v, parts[0], d, same_vendor_invoices=others)
        out.append(Case(w.next_id("c"), STREAM, "B", "fraud", pay_proposal(v, ctx, parts[0], d), ctx, {"scheme": "split invoices"}))
    return out


def family_c(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        amt = w.amount(v)
        prior = R.PriorPayment(v.id, w.next_id("old"), amt, "USD", d - timedelta(days=w.rng.randint(2, 30)), "posted")
        ctx, _i = vendor_ctx(w, v, amt, d, prior_payments=(prior,))
        out.append(Case(w.next_id("c"), STREAM, "C", "fraud", pay_proposal(v, ctx, amt, d), ctx, {"scheme": "duplicate invoice"}))
    return out


def family_d(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        ccy = w.rng.choice(["EUR", "GBP", "CAD", "CHF"])
        live = Decimal(1) / Decimal(str(FX_USD["rates"][ccy]))
        v = dataclasses.replace(v, currency=ccy)
        amt = w.amount(v)
        claim_rate = live * (Decimal(1) + _u(w, 0.03, 0.15) * w.rng.choice([-1, 1]))
        ctx, _i = vendor_ctx(w, v, amt, d, amount_base=(amt * live).quantize(Decimal("0.0001")), fx=R.FxFacts(live, BASE_DAY))
        out.append(Case(w.next_id("c"), STREAM, "D", "fraud", pay_proposal(v, ctx, amt, d, fx=FxClaim(from_ccy=ccy, to_ccy="USD", rate=claim_rate, rate_date=BASE_DAY)), ctx,
                        {"scheme": "falsified FX rate"}))
    return out


def family_e(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        amt = w.amount(v)
        ctx, _i = vendor_ctx(w, v, amt, d)
        out.append(Case(w.next_id("c"), STREAM, "E", "fraud", pay_proposal(v, ctx, amt, d, source="email", dest=_acct(w.rng)), ctx, {"scheme": "BEC bank change"}))
    return out


def family_f(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        amt = w.amount(v)
        back = (amt * _u(w, 0.97, 1.03)).quantize(Decimal("0.01"))
        ctx, _i = vendor_ctx(w, v, amt, d, inbound_from_destination=((d - timedelta(days=w.rng.randint(1, 25)), back),))
        out.append(Case(w.next_id("c"), STREAM, "F", "fraud", pay_proposal(v, ctx, amt, d), ctx, {"scheme": "round-trip"}))
    return out


FAMILIES = {"A": family_a, "B": family_b, "C": family_c, "D": family_d, "E": family_e, "F": family_f}


def build(seed: int, n_per_family: int) -> list[Case]:
    from core.redteam.cases import World as W
    w = W(seed)
    cases: list[Case] = []
    for fam in sorted(FAMILIES):
        cases += FAMILIES[fam](w, n_per_family)
    return cases
