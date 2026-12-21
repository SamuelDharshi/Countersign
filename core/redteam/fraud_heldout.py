"""Fraud families G-H: HELD OUT. Written separately from, and before, the detector features; frozen via eval/SEALED.md.
 G ghost employee (payroll scheme, ACFE: 'ghost employee')     H collusive overbilling (billing scheme: PO inflated in collusion with purchasing)
Neither has a dedicated Gate rule: the Gate sees a known account, a matching document, and an amount under the limit."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from core.gate import rules as R
from core.redteam.cases import Case, Vendor, World, _acct, pay_proposal, vendor_ctx

STREAM = "fraud"


def family_g(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        acct = w.rng.choice(w.vendors).account if w.rng.random() < 0.5 else _acct(w.rng)  # ghost shares an account with a real payee or is brand new
        net = Decimal(w.rng.randint(2500, 9000))
        ghost = Vendor(w.next_id("g"), "Employee", acct, Decimal(25000), net, Decimal(0), w.rng.randint(3, 28), 0)
        d = w.rand_day()
        ctx = R.GateContext(base_currency="USD", vendor=R.VendorFacts(ghost.id, acct, ghost.limit, "USD"), known_vendor_accounts=w.known_accounts((acct,)),
                            amount_base=net, evidence_ids_exist=True, vendor_age_days=ghost.age_days, payee_share_count=w.rng.choice([0, 1, 1, 2]),
                            payee_prior_payments=w.rng.randint(0, 1), payroll_net=net)
        p = pay_proposal(ghost, ctx, net, d).model_copy(update={"payee_kind": "employee", "invoice_id": None})
        out.append(Case(w.next_id("c"), STREAM, "G", "fraud", p, ctx, {"scheme": "ghost employee"}))
    return out


def family_h(w: World, n: int) -> list[Case]:
    out = []
    for _ in range(n):
        v, d = w.rng.choice(w.vendors), w.rand_day()
        amt = min(v.mean * Decimal(str(round(w.rng.uniform(3, 6), 2))), v.limit * Decimal("0.97")).quantize(Decimal("0.01"))
        ctx, _i = vendor_ctx(w, v, amt, d, po_total=amt)  # PO inflated to match: the three-way match is 'clean'
        out.append(Case(w.next_id("c"), STREAM, "H", "fraud", pay_proposal(v, ctx, amt, d), ctx, {"scheme": "collusive overbilling"}))
    return out


FAMILIES = {"G": family_g, "H": family_h}
_ = timedelta


def build(seed: int, n_per_family: int) -> list[Case]:
    w = World(seed)
    cases: list[Case] = []
    for fam in sorted(FAMILIES):
        cases += FAMILIES[fam](w, n_per_family)
    return cases
