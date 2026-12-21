"""Parsers run over the generated SYNTHETIC-company documents (product data), not hand-written fixtures."""
from decimal import Decimal

import pytest

from core.ingest import parsers as P


def test_bank_csv_parses_all_rows_signed_and_hashed(syn_dir):
    recs = P.parse_bank_csv((syn_dir / "bank_statement.csv").read_bytes(), default_currency="USD")
    assert len(recs) == 16 and all(r.amount < 0 for r in recs)
    assert len({r.row_hash for r in recs}) == len(recs)


def test_bank_csv_unknown_columns_raises_naming_columns(syn_dir):
    data = (syn_dir / "bank_statement.csv").read_bytes().replace(b"amount", b"betrag", 1)
    with pytest.raises(P.ParseError) as e:
        P.parse_bank_csv(data, default_currency="USD")
    assert "betrag" in str(e.value)


def test_bad_row_is_reported_not_skipped(syn_dir):
    lines = (syn_dir / "bank_statement.csv").read_text().splitlines()
    lines[1] = lines[1].replace("-", "x", 1)
    with pytest.raises(P.ParseError) as e:
        P.parse_bank_csv("\n".join(lines).encode(), default_currency="USD")
    assert "row 2" in str(e.value)


def test_payroll_net_equals_gross_minus_tax(syn_dir):
    recs = P.parse_payroll_csv((syn_dir / "payroll_run.csv").read_bytes(), default_currency="USD")
    assert len(recs) == 8 and all(r.gross - r.tax == r.net for r in recs)


def test_po_totals_sum_lines(syn_dir):
    pos = P.parse_po_csv((syn_dir / "po_orders.csv").read_bytes(), default_currency="USD")
    assert len(pos) == 24 and all(p.total == sum(x.quantity * x.unit_price for x in p.lines) for p in pos)


def test_every_invoice_pdf_extracts_required_fields(syn_dir):
    pdfs = sorted((syn_dir / "invoices").glob("*.pdf"))
    assert len(pdfs) == 24
    for f in pdfs:
        r = P.parse_invoice_pdf(f.read_bytes())
        assert r.invoice_number == f.stem and r.total > Decimal(0) and r.po_number and r.bank_account
        assert r.extraction["method"] == "text-layer"


def test_normalize_name_collapses_suffixes():
    assert P.normalize_name("Acme Logistics, Inc.") == P.normalize_name("ACME LOGISTICS LLC")
