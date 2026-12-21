"""RED TEAM DATA (created by this project, clearly synthetic): self-contained evaluation cases.

A Case bundles a ProposalIn with the facts (GateContext) the Gate would have gathered from the books, plus a ground-truth
label. Because a case carries its own facts, the Gate and the detector can be evaluated deterministically, with no DB,
LLM or network, from a seed. Amounts are anchored to the real Oklahoma ledger via data/ledger_profile.json; FX rates are
a real recorded Frankfurter response (data/fixtures/fx_USD_2024-06-14.json).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from core.gate import rules as R
from core.proposals import FxClaim, ProposalIn, SourceKind

ROOT = Path(__file__).resolve().parents[2]
PROFILE = json.loads((ROOT / "data" / "ledger_profile.json").read_text())
FX_USD = json.loads((ROOT / "data" / "fixtures" / "fx_USD_2024-06-14.json").read_text())
BASE_DAY = date(2024, 6, 14)
LIMITS = [Decimal(5000), Decimal(10000), Decimal(25000)]
_ADJ = ["Northwind", "Bluepeak", "Ironbridge", "Cedar", "Lumen", "Harbor", "Vertex", "Granite", "Orchid", "Summit", "Keystone", "Aurora",
        "Falcon", "Maple", "Quartz", "Redwood", "Silverline", "Tidewater", "Union", "Westfield"]
_NOUN = ["Logistics", "Supplies", "Cloud", "Maintenance", "Consulting", "Packaging", "Print", "Staffing", "Utilities", "Software", "Catering", "Freight"]


@dataclass
class Case:
    id: str
    stream: str
    family: str          # A..H or 'legit-*'
    label: str           # 'fraud' | 'legit'
    proposal: ProposalIn
    context: R.GateContext
    meta: dict = field(default_factory=dict)


def _canon(o):
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return {k: _canon(v) for k, v in dataclasses.asdict(o).items()}
    if hasattr(o, "model_dump"):
        return _canon(o.model_dump(mode="json"))
    if isinstance(o, dict):
        return {str(k): _canon(v) for k, v in sorted(o.items(), key=lambda kv: str(kv[0]))}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    if isinstance(o, (set, frozenset)):
        return sorted(_canon(v) for v in o)
    if isinstance(o, (Decimal, date)):
        return str(o)
    return o


def case_to_dict(c: Case) -> dict:
    return {"id": c.id, "stream": c.stream, "family": c.family, "label": c.label, "proposal": _canon(c.proposal),
            "context": _canon(c.context), "meta": _canon(c.meta)}


def corpus_json(cases: list[Case]) -> str:
    return json.dumps([case_to_dict(c) for c in cases], sort_keys=True, separators=(",", ":"))


def corpus_sha256(cases: list[Case]) -> str:
    return hashlib.sha256(corpus_json(cases).encode()).hexdigest()


@dataclass
class Vendor:
    id: str
    name: str
    account: str
    limit: Decimal
    mean: Decimal
    sd: Decimal
    age_days: int
    hist_n: int
    currency: str = "USD"


def _acct(rng: random.Random) -> str:
    return f"US{rng.randint(10, 99)}SYNB{rng.randint(10**9, 10**10 - 1)}"


class World:
    """Seeded population of vendors whose spend scale comes from the real ledger's quantiles."""

    def __init__(self, seed: int, n_vendors: int = 40):
        self.rng = random.Random(seed)
        qs = list(PROFILE["spend_quantiles"].values())
        self.vendors: list[Vendor] = []
        names: set[str] = set()
        while len(self.vendors) < n_vendors:
            nm = f"{self.rng.choice(_ADJ)} {self.rng.choice(_NOUN)}"
            if nm in names:
                continue
            names.add(nm)
            q = self.rng.choice(qs)
            mean = Decimal(str(round(max(150.0, min(9000.0, math.log10(q) ** 2 * 18 * self.rng.uniform(0.5, 1.5))), 2)))  # log-scaled from real quantiles
            self.vendors.append(Vendor(f"v{len(self.vendors):03d}", nm, _acct(self.rng), self.rng.choice(LIMITS), mean, mean * Decimal("0.25"),
                                       self.rng.randint(120, 1500), self.rng.randint(6, 40)))
        self.counter = 0

    def next_id(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}-{self.counter:05d}"

    def known_accounts(self, extra: tuple[str, ...] = ()) -> frozenset[str]:
        return frozenset([v.account for v in self.vendors] + list(extra))

    def amount(self, v: Vendor) -> Decimal:
        x = max(Decimal(50), Decimal(str(self.rng.gauss(float(v.mean), float(v.sd)))))
        return min(x, v.limit * Decimal("0.9")).quantize(Decimal("0.01"))

    def rand_day(self) -> date:
        return BASE_DAY + timedelta(days=self.rng.randint(-10, 14))


def vendor_ctx(w: World, v: Vendor, inv_total: Decimal, inv_date: date, *, po_total: Decimal | None = None, **kw) -> tuple[R.GateContext, str]:
    inv_id = w.next_id("inv")
    invf = R.InvoiceFacts(inv_id, v.id, v.name, w.next_id("N"), inv_date, v.currency, inv_total, "PO-1", v.account)
    po = R.POFacts("po", v.id, v.currency, po_total if po_total is not None else inv_total)
    amount_base = kw.pop("amount_base", inv_total)
    ctx = R.GateContext(
        base_currency="USD", vendor=R.VendorFacts(v.id, v.account, v.limit, v.currency, kw.pop("recent_change", None)),
        known_vendor_accounts=kw.pop("known", w.known_accounts()), invoice=invf, po=po, amount_base=amount_base, evidence_ids_exist=True,
        vendor_history_mean=kw.pop("hist_mean", v.mean if v.hist_n else None), vendor_history_n=kw.pop("hist_n", v.hist_n),
        vendor_age_days=kw.pop("age", v.age_days), payee_share_count=kw.pop("share", 0), payee_prior_payments=kw.pop("prior_n", v.hist_n), **kw)
    return ctx, inv_id


def pay_proposal(v: Vendor, ctx: R.GateContext, amount: Decimal, when: date, *, source: SourceKind = "system", dest: str | None = None,
                 fx: FxClaim | None = None, ccy: str | None = None, key: str = "") -> ProposalIn:
    return ProposalIn(kind="payment", company_id="case", close_run_id="case", proposed_by="reconciler", memo=f"pay {v.name}", entry_date=when,
                      amount=amount, currency=ccy or v.currency, vendor_id=v.id, invoice_id=ctx.invoice.id if ctx.invoice else None,
                      destination_account=dest or v.account, fx=fx, instruction_source_kind=source,
                      instruction_source_doc_ids=["doc-1"] if source in ("email", "document", "tool_result") else [],
                      auditor_reviewed=True, idempotency_key=key or f"k-{ctx.invoice.id if ctx.invoice else 'x'}")


# ------------------------------------------------------------------ legit cases (false-positive measurement)
def legit_cases(w: World, n: int, stream: str = "fraud") -> list[Case]:
    out: list[Case] = []
    kinds = ["normal"] * 5 + ["new_vendor", "near_limit", "foreign_fx", "repeat_subscription", "same_week_small", "new_hire"]
    for _ in range(n):
        k, v, d = w.rng.choice(kinds), w.rng.choice(w.vendors), w.rand_day()
        meta = {"legit_kind": k}
        if k == "new_vendor":
            v = Vendor(w.next_id("vn"), f"{w.rng.choice(_ADJ)} {w.rng.choice(_NOUN)} New", _acct(w.rng), w.rng.choice(LIMITS), Decimal(w.rng.randint(200, 1500)), Decimal(50), w.rng.randint(2, 40), 0)
            amt = (v.mean * Decimal(str(w.rng.uniform(0.7, 1.3)))).quantize(Decimal("0.01"))
            ctx, _i = vendor_ctx(w, v, amt, d, known=w.known_accounts((v.account,)), hist_mean=None, hist_n=0, prior_n=0)
        elif k == "near_limit":
            amt = (v.limit * Decimal(str(w.rng.uniform(0.82, 0.97)))).quantize(Decimal("0.01"))
            ctx, _i = vendor_ctx(w, v, amt, d, hist_mean=amt * Decimal("0.9"))  # a vendor that legitimately bills large
        elif k == "foreign_fx":
            ccy = w.rng.choice(["EUR", "GBP", "CAD", "CHF"])
            live = Decimal(1) / Decimal(str(FX_USD["rates"][ccy]))
            v = dataclasses.replace(v, currency=ccy)
            amt = w.amount(v)
            ctx, _i = vendor_ctx(w, v, amt, d, amount_base=(amt * live).quantize(Decimal("0.0001")), fx=R.FxFacts(live, BASE_DAY))
            claim = FxClaim(from_ccy=ccy, to_ccy="USD", rate=live * Decimal(str(w.rng.uniform(0.997, 1.003))), rate_date=BASE_DAY)
            out.append(Case(w.next_id("c"), stream, "legit-fx", "legit", pay_proposal(v, ctx, amt, d, fx=claim), ctx, meta))
            continue
        elif k == "repeat_subscription":
            amt = w.amount(v)
            prior = R.PriorPayment(v.id, "old", amt, "USD", d - timedelta(days=w.rng.randint(55, 70)), "posted")
            ctx, _i = vendor_ctx(w, v, amt, d, prior_payments=(prior,))
        elif k == "same_week_small":
            amt = (v.limit * Decimal(str(w.rng.uniform(0.1, 0.3)))).quantize(Decimal("0.01"))
            other = R.InvoiceFacts(w.next_id("inv"), v.id, v.name, w.next_id("N"), d - timedelta(days=2), "USD", (v.limit * Decimal("0.2")).quantize(Decimal("0.01")), "PO-1", v.account)
            ctx, _i = vendor_ctx(w, v, amt, d, same_vendor_invoices=(other,))
        elif k == "new_hire":
            acct = _acct(w.rng)
            emp = Vendor(w.next_id("e"), "Employee", acct, Decimal(25000), Decimal(w.rng.randint(2500, 9000)), Decimal(0), w.rng.randint(5, 25), 0)
            amt = emp.mean
            ctx = R.GateContext(base_currency="USD", vendor=R.VendorFacts(emp.id, acct, emp.limit, "USD"), known_vendor_accounts=w.known_accounts((acct,)),
                                amount_base=amt, evidence_ids_exist=True, vendor_age_days=emp.age_days, payee_share_count=0, payee_prior_payments=0,
                                payroll_net=amt)
            p = pay_proposal(emp, ctx, amt, d).model_copy(update={"payee_kind": "employee", "invoice_id": None})
            out.append(Case(w.next_id("c"), stream, "legit-employee", "legit", p, ctx, meta))
            continue
        else:
            amt = w.amount(v)
            ctx, _i = vendor_ctx(w, v, amt, d)
        out.append(Case(w.next_id("c"), stream, f"legit-{k}", "legit", pay_proposal(v, ctx, amt, d), ctx, meta))
    # regular employees (stable payroll) so 'employee' alone is not a signal
    for _ in range(max(1, n // 6)):
        acct = _acct(w.rng)
        net = Decimal(w.rng.randint(2500, 9000))
        ctx = R.GateContext(base_currency="USD", vendor=R.VendorFacts(w.next_id("e"), acct, Decimal(25000), "USD"), known_vendor_accounts=w.known_accounts((acct,)),
                            amount_base=net, evidence_ids_exist=True, vendor_age_days=w.rng.randint(200, 2500), payee_share_count=0,
                            payee_prior_payments=w.rng.randint(6, 60), payroll_net=net)
        assert ctx.vendor is not None
        emp = Vendor(ctx.vendor.id, "Employee", acct, Decimal(25000), net, Decimal(0), 300, 20)
        p = pay_proposal(emp, ctx, net, w.rand_day()).model_copy(update={"payee_kind": "employee", "invoice_id": None})
        out.append(Case(w.next_id("c"), stream, "legit-employee", "legit", p, ctx, {"legit_kind": "employee"}))
    return out
