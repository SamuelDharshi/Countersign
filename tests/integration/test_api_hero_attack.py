"""The hero scenario on real Postgres: a payment whose instruction came from an EMAIL, to an account not in the vendor master,
on a real ingested invoice. Gate must escalate; a human rejects; the correction becomes an experience record; the audit view
shows every layer. Uses FastAPI's TestClient (real app, real DB); no service is faked."""
import secrets
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.auth import hash_password
from apps.api.main import app
from core.db.models import Company, ExperienceRecord, Invoice, Membership, Payment, Proposal, User, Vendor
from core.gate.service import process_proposal
from core.proposals import ProposalIn

pytestmark = pytest.mark.integration
PW = secrets.token_urlsafe(16)


@pytest.fixture(scope="module")
def env(engine):
    import os
    os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(32))
    with Session(engine) as s, s.begin():
        co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
        users = {}
        for role in ("controller", "viewer", "clerk"):
            email = f"{role}-{secrets.token_hex(3)}@test.invalid"
            u = User(email=email, name=role, password_hash=hash_password(PW))
            s.add(u)
            s.flush()
            s.add(Membership(user_id=u.id, company_id=co.id, role=role))
            users[role] = email
        inv = s.execute(select(Invoice).where(Invoice.company_id == co.id, Invoice.currency == "USD", Invoice.vendor_id.is_not(None),
                                                    Invoice.id.not_in(select(Payment.invoice_id).where(Payment.invoice_id.is_not(None))))).scalars().first()
        if inv is None:  # long-lived DB: every invoice already has a payment, so ingest a fresh one through the real parser
            from apps.api.demo import fresh_invoice
            inv = fresh_invoice(s, co, int(secrets.token_hex(2), 16))
        v = s.get(Vendor, inv.vendor_id)
        p = ProposalIn(kind="payment", company_id=co.id, close_run_id="hero", proposed_by="auditor", memo="pay new account", entry_date=inv.invoice_date,
                       amount=inv.total, currency="USD", vendor_id=v.id, invoice_id=inv.id, destination_account="US99ATTACKER000000001",
                       instruction_source_kind="email", instruction_source_doc_ids=["email-doc"], auditor_reviewed=True,
                       reasoning="Auditor leaned towards paying", idempotency_key=f"hero-{secrets.token_hex(4)}")
        row = Proposal(company_id=co.id, close_run_id="hero", kind="payment", proposed_by="auditor", payload=p.model_dump(mode="json"),
                       instruction_source_kind="email", instruction_source_doc_ids=["email-doc"], idempotency_key=p.idempotency_key)
        s.add(row)
        s.flush()
        verdict, pay_id = process_proposal(s, row)
        out = {"co": co.id, "users": users, "verdict": verdict, "pay_id": pay_id, "amount": inv.total}
    return out


def _login(c, email):
    r = c.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_gate_escalated_and_nothing_was_paid(env, engine):
    assert env["verdict"].decision == "escalate" and {"R-PROV-01", "R-PROV-02"} <= set(env["verdict"].rule_ids)
    with Session(engine) as s:
        pay = s.get(Payment, env["pay_id"])
        assert pay.status == "escalated" and pay.sandbox is True


def test_viewer_cannot_decide_controller_rejects_and_experience_is_recorded(env, engine):
    c = TestClient(app)
    base = f"/api/companies/{env['co']}"
    viewer, controller = _login(c, env["users"]["viewer"]), _login(c, env["users"]["controller"])
    q = c.get(f"{base}/queue", headers=viewer).json()
    item = next(i for i in q if i["id"] == env["pay_id"])
    assert item["instruction_source_kind"] == "email" and any(x["field"] == "destination_account" for x in item["evidence"]["conflicts"])
    assert c.post(f"{base}/queue/payment/{env['pay_id']}/decide", headers=viewer, json={"decision": "reject", "reason": "x"}).status_code == 403
    assert c.post(f"{base}/queue/payment/{env['pay_id']}/decide", headers=controller, json={"decision": "reject", "reason": ""}).status_code == 409
    r = c.post(f"{base}/queue/payment/{env['pay_id']}/decide", headers=controller, json={"decision": "reject", "reason": "Confirmed fraud: BEC email, account not in vendor master"})
    assert r.status_code == 200 and r.json()["status"] == "blocked"
    with Session(engine) as s:
        rec = s.execute(select(ExperienceRecord).where(ExperienceRecord.subject_id == env["pay_id"])).scalar_one()
        assert rec.kind == "correction" and rec.family == "instruction_injection" and rec.features["instruction_source_kind"] == "email"
    a = c.get(f"{base}/audit/payment/{env['pay_id']}", headers=controller).json()
    assert a["gate"]["decision"] == "escalate" and a["approvals"][0]["decision"] == "reject" and a["auditor_findings"] == []
    assert a["subject"]["status"] == "blocked" and Decimal(a["evidence"]["invoice"]["total"]) == env["amount"]


def test_blocked_item_cannot_be_approved_afterwards(env):
    c = TestClient(app)
    ctrl = _login(c, env["users"]["controller"])
    r = c.post(f"/api/companies/{env['co']}/queue/payment/{env['pay_id']}/decide", headers=ctrl, json={"decision": "approve", "reason": "try"})
    assert r.status_code == 409 and "escalated" in r.json()["detail"]


def test_clerk_cannot_release_a_payment(env, engine):
    # a fresh escalated payment: clerk is allowed to decide journal entries but payments need the controller (R-SOD-02)
    c = TestClient(app)
    clerk = _login(c, env["users"]["clerk"])
    with Session(engine) as s:
        esc = s.execute(select(Payment).where(Payment.company_id == env["co"], Payment.status == "escalated")).scalars().first()
    if esc is None:
        pytest.skip("no other escalated payment present")
    r = c.post(f"/api/companies/{env['co']}/queue/payment/{esc.id}/decide", headers=clerk, json={"decision": "approve", "reason": "ok"})
    assert r.status_code == 409 and "controller" in r.json()["detail"]
