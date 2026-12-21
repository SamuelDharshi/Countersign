"""Exports and workspaces on real Postgres through the real API."""
import secrets

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from tests.integration.test_api_hero_attack import _login, env  # noqa: F401

pytestmark = pytest.mark.integration


def test_exports_rbac_and_workspace_isolation(env):  # noqa: F811
    c, base = TestClient(app), f"/api/companies/{env['co']}"
    ctrl, viewer = _login(c, env["users"]["controller"]), _login(c, env["users"]["viewer"])
    for kind in ("trial_balance", "exceptions", "variance"):
        assert c.get(f"{base}/reports/{kind}.csv", headers=ctrl).status_code == 200
    pdf = c.get(f"{base}/reports/exceptions.pdf", headers=ctrl)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "R-PROV" in c.get(f"{base}/reports/exceptions.csv", headers=ctrl).text   # the hero escalation is in the exceptions log
    assert c.get(f"{base}/reports/exceptions.csv", headers=viewer).status_code == 403   # viewers cannot export
    assert c.get(f"{base}/connectors/xero_manual_journal_csv/export", headers=ctrl).status_code == 200
    other = c.post("/api/companies", headers=ctrl, json={"name": f"Second workspace {secrets.token_hex(3)}"}).json()["id"]
    assert c.post("/api/companies", headers=ctrl, json={"name": "Meridian Components Ltd (SYNTHETIC)"}).status_code == 409
    assert c.get(f"/api/companies/{other}/queue", headers=viewer).status_code == 403    # no membership => no access
