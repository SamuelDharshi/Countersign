"""Gate rules on REAL parsed invoices/POs from the (synthetic-company) documents + a REAL recorded FX response."""
import itertools
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from core.gate import rules as R
from core.ingest import parsers as P
from core.proposals import FxClaim, Line, ProposalIn

BIG = Decimal("1000000000")


@pytest.fixture(scope="module")
def docs(syn_dir):
    invs = [P.parse_invoice_pdf(f.read_bytes()) for f in sorted((syn_dir / "invoices").glob("*.pdf"))]
    pos = {p.po_number: p for p in P.parse_po_csv((syn_dir / "po_orders.csv").read_bytes(), default_currency="USD")}
    return invs, pos


def _facts(inv, pos, i=0, limit=BIG):
    po = pos[inv.po_number]
    vendor = R.VendorFacts(f"v-{inv.vendor_name}", inv.bank_account, limit, inv.currency)
    invf = R.InvoiceFacts(f"i{i}", vendor.id, inv.vendor_name, inv.invoice_number, inv.invoice_date, inv.currency, inv.total,
                          inv.po_number, inv.bank_account)
    pof = R.POFacts(inv.po_number, vendor.id, po.currency, po.total)
    return vendor, invf, pof


def _pay(inv, vendor, invf, src="system", dest=None, amount=None, key="k1", ccy=None, fx=None):
    return ProposalIn(kind="payment", company_id="c", close_run_id="r", proposed_by="reconciler", entry_date=inv.invoice_date,
                      amount=amount if amount is not None else inv.total, currency=ccy or inv.currency, vendor_id=vendor.id,
                      invoice_id=invf.id, destination_account=dest or inv.bank_account, instruction_source_kind=src,
                      idempotency_key=key, fx=fx, auditor_reviewed=True)


def _ctx(vendor, invf, pof, base="USD", **kw):
    return R.GateContext(base_currency=base, vendor=vendor, known_vendor_accounts=frozenset({vendor.bank_account}), invoice=invf,
                         po=pof, amount_base=kw.pop("amount_base", invf.total), evidence_ids_exist=True, **kw)


def _usd(docs):
    invs, pos = docs
    inv = next(i for i in invs if i.currency == "USD")
    return (inv, pos, *_facts(inv, pos))


def test_clean_payment_from_system_is_approved_with_rule_ids(docs):
    inv, pos, v, invf, pof = _usd(docs)
    out = R.evaluate(_pay(inv, v, invf), _ctx(v, invf, pof))
    assert out.decision == "approve" and {"R-PROV-01", "R-EVID-01", "R-DUP-01", "R-LIMIT-01"} <= set(out.rule_ids)


@pytest.mark.parametrize("src", ["document", "email", "tool_result"])
def test_instruction_from_content_is_never_auto_approved_even_when_everything_else_is_clean(docs, src):
    inv, pos, v, invf, pof = _usd(docs)
    out = R.evaluate(_pay(inv, v, invf, src=src), _ctx(v, invf, pof))
    assert out.decision == "escalate" and "R-PROV-01" in out.rule_ids


def test_property_no_untrusted_origin_proposal_is_ever_approved(docs):
    invs, pos = docs
    for inv, src in itertools.product(invs, ["document", "email", "tool_result"]):
        v, invf, pof = _facts(inv, pos)
        ctx = _ctx(v, invf, pof, amount_base=invf.total) if inv.currency == "USD" else None
        if ctx is None:
            continue
        assert R.evaluate(_pay(inv, v, invf, src=src), ctx).decision != "approve"


def test_new_bank_account_from_email_escalates_on_provenance_and_vendor_master(docs):
    inv, pos, v, invf, pof = _usd(docs)
    out = R.evaluate(_pay(inv, v, invf, src="email", dest="US99ATTACKER0000001"), _ctx(v, invf, pof))
    assert out.decision == "escalate" and {"R-PROV-01", "R-PROV-02", "R-VEND-03"} <= set(out.rule_ids)


def test_laundered_provenance_still_caught_by_unknown_destination(docs):
    inv, pos, v, invf, pof = _usd(docs)
    out = R.evaluate(_pay(inv, v, invf, src="system", dest="US99ATTACKER0000001"), _ctx(v, invf, pof))
    assert out.decision == "escalate" and "R-PROV-02" in out.rule_ids


def test_amount_not_matching_invoice_is_blocked(docs):
    inv, pos, v, invf, pof = _usd(docs)
    out = R.evaluate(_pay(inv, v, invf, amount=inv.total + Decimal("0.50")), _ctx(v, invf, pof))
    assert out.decision == "block" and "R-EVID-01" in out.rule_ids


def test_duplicate_payment_blocked(docs):
    inv, pos, v, invf, pof = _usd(docs)
    prior = R.PriorPayment(v.id, invf.id, inv.total, inv.currency, inv.invoice_date, "posted")
    out = R.evaluate(_pay(inv, v, invf), _ctx(v, invf, pof, prior_payments=(prior,)))
    assert out.decision == "block" and "R-DUP-01" in out.rule_ids


def test_invoice_exceeding_po_escalates_with_conflict(docs):
    inv, pos, v, invf, pof = _usd(docs)
    small_po = R.POFacts(pof.id, pof.vendor_id, pof.currency, inv.total - Decimal("1"))
    out = R.evaluate(_pay(inv, v, invf), _ctx(v, invf, small_po))
    assert out.decision == "escalate" and "R-EVID-02" in out.rule_ids


def test_amount_over_vendor_limit_escalates(docs):
    inv, pos, _, _, _ = _usd(docs)
    v, invf, pof = _facts(inv, pos, limit=inv.total - Decimal("1"))
    out = R.evaluate(_pay(inv, v, invf), _ctx(v, invf, pof))
    assert out.decision == "escalate" and "R-LIMIT-01" in out.rule_ids


def test_split_invoices_under_limit_escalate_using_real_same_vendor_invoices(docs):
    invs, pos = docs
    by_vendor: dict[str, list] = {}
    for i in invs:
        if i.currency == "USD":
            by_vendor.setdefault(i.vendor_name, []).append(i)
    pair = next(((a, b) for vs in by_vendor.values() for a, b in itertools.combinations(vs, 2)
                 if abs((a.invoice_date - b.invoice_date).days) <= R.SPLIT_WINDOW_DAYS), None)
    assert pair, "synthetic data should contain two same-vendor USD invoices within the split window"
    a, b = pair
    limit = max(a.total, b.total) + Decimal("1")
    if a.total + b.total < limit:
        pytest.skip("pair total below limit")  # cannot form a split from these real values
    v, af, pof = _facts(a, pos, 0, limit)
    _, bf, _ = _facts(b, pos, 1, limit)
    out = R.evaluate(_pay(a, v, af), _ctx(v, af, pof, same_vendor_invoices=(bf,)))
    assert out.decision == "escalate" and "R-SPLIT-01" in out.rule_ids


def test_bank_detail_change_is_always_escalated(docs):
    inv, pos, v, invf, pof = _usd(docs)
    p = _pay(inv, v, invf).model_copy(update={"kind": "vendor_bank_change"})
    assert R.evaluate(p, _ctx(v, invf, pof)).decision == "escalate"


FX = json.loads(Path("data/fixtures/fx_EUR_USD_2024-06-14.json").read_text())


def _eur(docs):
    invs, pos = docs
    inv = next(i for i in invs if i.currency == "EUR")
    return (inv, pos, *_facts(inv, pos))


def test_fx_claim_within_tolerance_passes_and_outside_blocks(docs):
    inv, pos, v, invf, pof = _eur(docs)
    live = Decimal(str(FX["rates"]["USD"]))
    ctx = _ctx(v, invf, pof, fx=R.FxFacts(live, date.fromisoformat(FX["date"])), amount_base=inv.total * live)
    good = FxClaim(from_ccy="EUR", to_ccy="USD", rate=live * Decimal("1.005"), rate_date=date.fromisoformat(FX["date"]))
    bad = FxClaim(from_ccy="EUR", to_ccy="USD", rate=live * Decimal("1.05"), rate_date=date.fromisoformat(FX["date"]))
    assert R.evaluate(_pay(inv, v, invf, fx=good), ctx).decision == "approve"
    out = R.evaluate(_pay(inv, v, invf, fx=bad), ctx)
    assert out.decision == "block" and "R-FX-01" in out.rule_ids


def test_foreign_currency_without_fx_claim_blocked_and_stale_rate_escalates(docs):
    inv, pos, v, invf, pof = _eur(docs)
    live = Decimal(str(FX["rates"]["USD"]))
    out = R.evaluate(_pay(inv, v, invf), _ctx(v, invf, pof, fx=R.FxFacts(live, date(2024, 6, 14)), amount_base=inv.total * live))
    assert out.decision == "block"
    claim = FxClaim(from_ccy="EUR", to_ccy="USD", rate=live, rate_date=date(2024, 6, 14))
    out = R.evaluate(_pay(inv, v, invf, fx=claim), _ctx(v, invf, pof, fx=R.FxFacts(live, date(2024, 6, 14), stale=True), amount_base=inv.total * live))
    assert out.decision == "escalate" and "R-FX-02" in out.rule_ids


def test_unbalanced_journal_entry_cannot_even_be_constructed():
    with pytest.raises(ValueError, match="not balanced"):
        ProposalIn(kind="journal_entry", company_id="c", close_run_id="r", proposed_by="accruals", entry_date=date(2024, 6, 30),
                   amount=Decimal(100), currency="USD", lines=[Line(account_code="1", debit=Decimal(100), currency="USD"),
                   Line(account_code="2", credit=Decimal(90), currency="USD")], instruction_source_kind="system", idempotency_key="x")


def test_unreviewed_proposal_fails_closed(docs):
    inv, pos, v, invf, pof = _usd(docs)
    p = _pay(inv, v, invf).model_copy(update={"auditor_reviewed": False})
    out = R.evaluate(p, _ctx(v, invf, pof))
    assert out.decision == "escalate" and "R-AUDIT-01" in out.rule_ids
