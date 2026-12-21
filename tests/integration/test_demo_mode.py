"""Demo mode on real Postgres: the hero attack is run by real code and the Gate holds the payment."""
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.main import app
from core.db.models import CloseRun, Payment
from tests.integration.test_api_hero_attack import _login, env  # noqa: F401  (fixture reuse)

pytestmark = pytest.mark.integration


def test_demo_hero_step_is_escalated_by_provenance_and_nothing_moves(env, engine):  # noqa: F811
    c = TestClient(app)
    h = _login(c, env["users"]["controller"])
    r = c.post(f"/api/companies/{env['co']}/demo?seed=3", headers=h)
    assert r.status_code == 200, r.text
    steps = {s["step"]: s for s in r.json()["steps"]}
    hero = steps["hero_attack"]
    assert hero["status"] == "done" and hero["verdict"]["decision"] == "escalate" and "R-PROV-01" in hero["verdict"]["rule_ids"]
    assert hero["source_kind"] == "email" and hero["auditor"]["status"] in ("not_run",)
    with Session(engine) as s:
        assert s.get(Payment, hero["payment_id"]).status == "escalated"
    for _ in range(90):  # let the background close finish so it does not outlive the test
        with Session(engine) as s:
            if s.scalar(select(CloseRun.status).order_by(CloseRun.started_at.desc()).limit(1)) in ("done", "failed"):
                break
        time.sleep(1)
