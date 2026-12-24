"""Real Postgres + real API app (FastAPI TestClient against the real app object)."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.auth import hash_password
from core.db.models import Company, Membership, User

pytestmark = pytest.mark.integration


@pytest.fixture()
def client_and_ids(engine):
    from apps.api.main import app
    tag = uuid.uuid4().hex[:8]
    with Session(engine) as s:
        co = Company(name=f"Agents Test {tag}", base_currency="USD", is_synthetic=False)
        u = User(email=f"reg-{tag}@example.test", name="Reg", password_hash=hash_password("a-long-password-1"))
        s.add_all([co, u]); s.flush()
        s.add(Membership(user_id=u.id, company_id=co.id, role="controller"))
        cid, email = co.id, u.email
        s.commit()
    with TestClient(app) as c:
        tok = c.post("/api/auth/login", json={"email": email, "password": "a-long-password-1"}).json()["token"]
        yield c, cid, {"Authorization": f"Bearer {tok}"}


def test_catalog_is_public_and_lists_the_four_builtin_agents(client_and_ids):
    c, _, _ = client_and_ids
    j = c.get("/api/agents/catalog").json()
    assert [a["id"] for a in j["agents"]] == ["reconciler", "accruals", "variance", "auditor"]
    assert "journal_entry" in j["proposal_kinds"] and "invoices_in_period" in j["tools"]


def test_register_list_and_validation(client_and_ids):
    c, cid, h = client_and_ids
    body = {"name": "Tax Checker", "summary": "Checks tax codes on invoices.", "proposes": ["journal_entry"], "tools": ["invoices_in_period"]}
    r = c.post(f"/api/companies/{cid}/agents", json=body, headers=h)
    assert r.status_code == 201 and r.json()["status"] == "registered" and r.json()["builtin"] is False
    assert [a["name"] for a in c.get(f"/api/companies/{cid}/agents", headers=h).json()] == ["Tax Checker"]
    assert c.post(f"/api/companies/{cid}/agents", json=body, headers=h).status_code == 409           # duplicate name
    assert c.post(f"/api/companies/{cid}/agents", json={**body, "name": "auditor"}, headers=h).status_code == 409  # built-in name
    assert c.post(f"/api/companies/{cid}/agents", json={**body, "name": "X1", "tools": ["write_ledger"]}, headers=h).status_code == 422
    assert c.post(f"/api/companies/{cid}/agents", json={**body, "name": "X2", "proposes": ["post_entry"]}, headers=h).status_code == 422
    assert c.get(f"/api/companies/{cid}/agents").status_code == 401                                   # auth required


def test_registration_stores_no_ledger_access(client_and_ids, engine):
    """A registered agent is a row of declared capabilities; it creates no entries or payments."""
    from core.db.models import JournalEntry, Payment
    c, cid, h = client_and_ids
    c.post(f"/api/companies/{cid}/agents", json={"name": "Declarer", "summary": "x", "proposes": ["payment"], "tools": []}, headers=h)
    with Session(engine) as s:
        assert s.execute(select(JournalEntry).where(JournalEntry.company_id == cid)).first() is None
        assert s.execute(select(Payment).where(Payment.company_id == cid)).first() is None
