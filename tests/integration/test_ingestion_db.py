"""Real Postgres + real FX API. Run: pytest -m integration (needs DATABASE_URL and network)."""
from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from core.db.models import BankLine, Company, Invoice, SourceDocument, VendorEmail
from core.ingest.service import ingest_path
from core.tools.fx import get_rate

pytestmark = pytest.mark.integration


def test_every_row_has_provenance(engine):
    with Session(engine) as s:
        for m in (BankLine, Invoice):
            n = s.scalar(select(func.count()).select_from(m).where(m.source_doc_id.is_(None) | m.source_kind.is_(None)))
            assert n == 0


def test_duplicate_submission_is_idempotent(engine, syn_dir):
    with Session(engine) as s:
        co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
        before = s.scalar(select(func.count()).select_from(BankLine))
        r = ingest_path(s, co, syn_dir / "bank_statement.csv")
        assert r.duplicate and r.rows == 0
        assert s.scalar(select(func.count()).select_from(BankLine)) == before
        assert s.scalar(select(func.count()).select_from(SourceDocument).where(SourceDocument.filename == "bank_statement.csv")) == 1


def test_trace_events_are_append_only(engine):
    with engine.begin() as c:
        c.execute(text("insert into trace_events(run_id, seq, kind, actor, payload, created_at) values ('t', 1, 'state_change', 'test', '{}', now())"
                       " on conflict do nothing"))
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as c:
        c.execute(text("update trace_events set actor='x' where run_id='t'"))


def test_live_fx_rate_is_real_and_stored(engine):
    with Session(engine) as s:
        r = get_rate(s, "USD", "EUR", date(2024, 6, 14))
        assert not r.stale and 0.5 < r.rate < 1.5 and r.provider_url.startswith("https://")
        s.commit()


def test_vendor_email_table_exists_and_is_email_kind(engine):
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(VendorEmail).where(VendorEmail.source_kind != "email")) == 0
