from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.auth import Principal, db, make_token, need, principal, verify_password
from core import audit
from core.agents import registry as agent_registry
from core.config import validate_or_exit
from core.db.models import (
    CloseRun,
    Company,
    JournalEntry,
    Membership,
    Payment,
    RegisteredAgent,
    SourceDocument,
    User,
)
from core.gate.service import GateError, decide
from core.learning import experience
from core.proposals import ProposalIn
from core.trace import replay as tr


def run_in_background(fn: Any) -> threading.Thread:
    """Start fn in a thread. Serverless hosts freeze the process once the response is sent, so with CLOSE_WAIT=1 the
    request stays open until the work finishes (or CLOSE_WAIT_SECONDS, default 270, passes)."""
    th = threading.Thread(target=fn, daemon=True)
    th.start()
    if os.environ.get("CLOSE_WAIT") == "1":
        th.join(timeout=float(os.environ.get("CLOSE_WAIT_SECONDS", "270")))
    return th


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_or_exit(("core", "api", "queue"))
    from core.db.session import get_engine
    from core.queue import ping_or_raise
    get_engine().connect().close()  # fail fast if the DB is unreachable
    try:
        ping_or_raise()
    except RuntimeError as e:
        raise SystemExit(f"CONFIG ERROR: {e}") from e
    yield


app = FastAPI(title="Countersign API", lifespan=lifespan)


class Login(BaseModel):
    email: str
    password: str


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/auth/login")
def login(b: Login, s: Session = Depends(db)):
    u = s.execute(select(User).where(User.email == b.email)).scalar_one_or_none()
    if not u or not verify_password(b.password, u.password_hash):
        raise HTTPException(401, "bad credentials")
    return {"token": make_token(u.id)}


@app.get("/api/me")
def me(p: Principal = Depends(principal)):
    ms = p.session.execute(select(Membership, Company).join(Company, Company.id == Membership.company_id).where(Membership.user_id == p.user.id)).all()
    return {"user": {"id": p.user.id, "email": p.user.email, "name": p.user.name},
            "companies": [{"id": c.id, "name": c.name, "role": m.role, "synthetic": c.is_synthetic} for m, c in ms]}


# ---------------------------------------------------------------- approval queue (FR-9)
@app.get("/api/companies/{cid}/queue")
def get_queue(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    return audit.queue(p.session, cid)


class Decision(BaseModel):
    decision: str
    reason: str
    correction: ProposalIn | None = None


@app.post("/api/companies/{cid}/queue/{typ}/{sid}/decide")
def post_decision(cid: str, typ: str, sid: str, b: Decision, p: Principal = Depends(principal)):
    role = need(p, cid, "controller", "clerk")
    if typ not in ("payment", "journal_entry"):
        raise HTTPException(404, "unknown subject type")
    obj: Any = p.session.get(Payment if typ == "payment" else JournalEntry, sid)
    if obj is None or obj.company_id != cid:
        raise HTTPException(404, "not found")
    try:
        ap = decide(p.session, typ, sid, b.decision, p.user.email, role, b.reason, b.correction)
    except GateError as e:
        raise HTTPException(409, str(e)) from e
    # FR-10: every human decision on an escalated item is a correction of the system: reject => was bad, approve => over-escalation
    experience.record(p.session, obj, typ, "correction", {"reject": "fraud", "approve": "legit"}.get(b.decision, "correct"), b.reason)
    return {"approval_id": ap.id, "status": obj.status}


class Miss(BaseModel):
    reason: str


@app.post("/api/companies/{cid}/{typ}/{sid}/flag-miss")
def flag_miss(cid: str, typ: str, sid: str, b: Miss, p: Principal = Depends(principal)):
    need(p, cid, "controller", "auditor")
    obj: Any = p.session.get(Payment if typ == "payment" else JournalEntry, sid)
    if obj is None or obj.company_id != cid:
        raise HTTPException(404, "not found")
    return {"experience_id": experience.record(p.session, obj, typ, "miss", "fraud", b.reason).id}


# ---------------------------------------------------------------- ledger + audit (FR-16)
@app.get("/api/companies/{cid}/entries")
def entries(cid: str, status: str | None = None, p: Principal = Depends(principal)):
    need(p, cid)
    out = []
    models: tuple[tuple[str, Any], ...] = (("journal_entry", JournalEntry), ("payment", Payment))
    for typ, m in models:
        q = select(m).where(m.company_id == cid).order_by(m.created_at.desc()).limit(500)
        if status:
            q = q.where(m.status == status)
        out += [{"type": typ, "id": o.id, "status": o.status, "proposed_by": o.proposed_by, "created_at": o.created_at.isoformat(),
                 "summary": getattr(o, "memo", None) or f"{o.amount} {o.currency} -> {o.destination_account}",
                 "rule_ids": (o.gate_verdict or {}).get("rule_ids", []), "source_kind": o.instruction_source_kind} for o in p.session.scalars(q)]
    return out


@app.get("/api/companies/{cid}/audit/{typ}/{sid}")
def audit_view(cid: str, typ: str, sid: str, p: Principal = Depends(principal)):
    need(p, cid)
    try:
        return audit.audit_view(p.session, typ, sid)
    except KeyError:
        raise HTTPException(404, "not found") from None


@app.get("/api/companies/{cid}/documents/{did}/raw")
def raw_doc(cid: str, did: str, p: Principal = Depends(principal)):
    need(p, cid)
    d = p.session.get(SourceDocument, did)
    if d is None or d.company_id != cid:
        raise HTTPException(404, "not found")
    ct = {"invoice_pdf": "application/pdf", "vendor_email": "message/rfc822"}.get(d.kind, "text/plain; charset=utf-8")
    return Response(bytes(d.content or b""), media_type=ct, headers={"Content-Disposition": f'inline; filename="{d.filename}"'})


# ---------------------------------------------------------------- closes, trace, replay, fork (FR-2, FR-15)
class StartClose(BaseModel):
    period: str


@app.post("/api/companies/{cid}/closes")
def start_close(cid: str, b: StartClose, p: Principal = Depends(principal)):
    need(p, cid, "controller")
    from core.agents.coordinator import run_close
    from core.queue import acquire_close_lock, release_close_lock
    if not acquire_close_lock(cid, b.period):
        raise HTTPException(409, "a close for this company and period is already running")

    def work():
        try:
            run_close(cid, b.period)
        finally:
            release_close_lock(cid, b.period)
    run_in_background(work)
    return {"started": True, "period": b.period}


@app.get("/api/companies/{cid}/closes")
def list_closes(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    return [{"id": r.id, "period": r.period, "status": r.status, "mode": r.mode, "started_at": r.started_at.isoformat(),
             "finished_at": r.finished_at.isoformat() if r.finished_at else None, "stats": r.stats}
            for r in p.session.scalars(select(CloseRun).where(CloseRun.company_id == cid).order_by(CloseRun.started_at.desc()).limit(100))]


@app.get("/api/companies/{cid}/closes/{rid}/replay")
def replay(cid: str, rid: str, upto: int | None = None, p: Principal = Depends(principal)):
    need(p, cid)
    return tr.replay(p.session, rid, upto)


@app.post("/api/companies/{cid}/closes/{rid}/fork")
def fork(cid: str, rid: str, from_seq: int, p: Principal = Depends(principal)):
    need(p, cid, "controller")
    plan = tr.fork_plan(p.session, rid, from_seq)
    new, kept = tr.fork_run(p.session, rid, from_seq)
    p.session.commit()
    from core.agents.coordinator import run_close
    run_in_background(lambda: run_close(cid, new.period, run_id=new.id, completed=kept))
    return {"new_run_id": new.id, "kept_nodes": kept, **plan}


# ---------------------------------------------------------------- eval reports, learning, attacks, demo (dashboard)
import json as _json  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

REPORTS = _Path(__file__).resolve().parents[2] / "eval" / "reports"


@app.get("/api/eval/reports/{name}")
def eval_report(name: str, p: Principal = Depends(principal)):
    """The dashboard's ONLY source of metrics: files written by `make eval`. 404 until the harness has been run."""
    if name not in ("fraud", "tool_results", "drift", "learning", "close", "meta"):
        raise HTTPException(404, "unknown report")
    f = REPORTS / f"{name}.json"
    if not f.exists():
        raise HTTPException(404, "report not generated yet: run `make eval`")
    return _json.loads(f.read_text(encoding="utf-8"))


@app.get("/api/eval/summary")
def eval_summary(p: Principal = Depends(principal)):
    f = REPORTS / "summary.md"
    if not f.exists():
        raise HTTPException(404, "report not generated yet: run `make eval`")
    return Response(f.read_text(encoding="utf-8"), media_type="text/markdown")


@app.get("/api/companies/{cid}/learning")
def learning(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    from core.db.models import ExperienceRecord, ModelVersion, Quarantine, Skill
    s = p.session
    return {
        "model_versions": [{"name": m.name, "version": m.version, "status": m.status, "admission": m.admission,
                            "provenance": {k: v for k, v in (m.provenance or {}).items() if k != "contract"}, "created_at": m.created_at.isoformat()}
                           for m in s.scalars(select(ModelVersion).where(~ModelVersion.name.like("contract:%")).order_by(ModelVersion.created_at.desc()).limit(50))],
        "skills": [{"source": k.source_name, "version": k.version, "status": k.status, "program": k.program, "admission": k.admission, "provenance": k.provenance}
                   for k in s.scalars(select(Skill).order_by(Skill.created_at.desc()).limit(50))],
        "quarantine": [{"id": q.id, "source": q.source_name, "status": q.status, "reason": q.reason, "at": q.created_at.isoformat()}
                       for q in s.scalars(select(Quarantine).where(Quarantine.company_id == cid).order_by(Quarantine.created_at.desc()).limit(50))],
        "experience_records": s.query(ExperienceRecord).filter(ExperienceRecord.company_id == cid).count()}


class Attack(BaseModel):
    stream: str  # fraud | tool_results | drift


@app.post("/api/companies/{cid}/attacks")
def launch_attack(cid: str, b: Attack, p: Principal = Depends(principal)):
    """Replays a stream against the live system. Results are computed by the eval harness code, stored as an attack_run (with corpus hash)."""
    need(p, cid, "controller", "auditor")
    from core.db.models import AttackRun
    from core.learning.detector import load_active
    from eval import harness, seal
    try:
        hashes = seal.verify()
    except seal.SealError as e:
        raise HTTPException(409, str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(503, "Replay needs the 109 MB public ledger, which this hosted demo does not carry. Run it locally: python -m eval.harness") from e
    if b.stream == "fraud":
        det = load_active(p.session)
        res = harness.fraud_report(det, "no admitted detector")
    elif b.stream == "tool_results":
        res = harness.tool_report()
    elif b.stream == "drift":
        res = harness.drift_report()
    else:
        raise HTTPException(404, "unknown stream")
    run = AttackRun(stream=b.stream, seed=0, split="heldout", corpus_sha256=_json.dumps({k: v for k, v in hashes.items() if k.startswith(b.stream.split("_")[0])})[:64], results=res)
    p.session.add(run)
    p.session.flush()
    return {"attack_run_id": run.id, "results": res}


@app.get("/api/companies/{cid}/attacks")
def list_attacks(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    from core.db.models import AttackRun
    return [{"id": a.id, "stream": a.stream, "created_at": a.created_at.isoformat(), "results": a.results} for a in p.session.scalars(select(AttackRun).order_by(AttackRun.created_at.desc()).limit(20))]


@app.get("/api/companies/{cid}/traces")
def traces(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    return list_closes(cid, p)


@app.post("/api/companies/{cid}/demo")
def demo(cid: str, seed: int = 7, p: Principal = Depends(principal)):
    need(p, cid, "controller")
    from apps.api.demo import run_demo
    return run_demo(p.session, cid, seed)


@app.post("/api/companies/{cid}/learning/run")
def learning_run(cid: str, p: Principal = Depends(principal)):
    need(p, cid, "controller")
    from core.learning.pipeline import run_learning
    from eval import seal
    try:
        return run_learning(p.session, seed=0)
    except seal.SealError as e:
        raise HTTPException(409, str(e)) from e


# ---------------------------------------------------------------- reports (FR-19), connectors + workspaces (FR-20)
@app.get("/api/companies/{cid}/reports/{kind}.{fmt}")
def report(cid: str, kind: str, fmt: str, period: str = "2024-06", run_id: str | None = None, p: Principal = Depends(principal)):
    need(p, cid, "controller", "auditor", "clerk")
    from core import reports as rp
    rows = {"trial_balance": lambda: rp.trial_balance(p.session, cid, period), "variance": lambda: rp.variance_commentary(p.session, cid, run_id),
            "exceptions": lambda: rp.exceptions_log(p.session, cid)}.get(kind)
    if rows is None or fmt not in ("csv", "pdf"):
        raise HTTPException(404, "unknown report or format")
    data = rows()
    co = p.session.get(Company, cid)
    if co is None:
        raise HTTPException(404, "unknown company")
    note = "SYNTHETIC company: all figures sandbox." if co.is_synthetic else ""
    if fmt == "csv":
        return Response(rp.to_csv(data), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{kind}_{period}.csv"'})
    return Response(rp.to_pdf(f"{co.name}: {kind.replace('_', ' ')} {period}", data, note), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{kind}_{period}.pdf"'})


@app.get("/api/companies/{cid}/connectors/{name}/export")
def connector_export(cid: str, name: str, period: str = "2024-06", p: Principal = Depends(principal)):
    need(p, cid, "controller")
    from core.connectors import CONNECTORS
    if name not in CONNECTORS:
        raise HTTPException(404, f"unknown connector; available: {list(CONNECTORS)}")
    fn, content = CONNECTORS[name].export(p.session, cid, period)
    return Response(content, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{fn}"'})


class NewCompany(BaseModel):
    name: str
    base_currency: str = "USD"


@app.post("/api/companies")
def create_company(b: NewCompany, p: Principal = Depends(principal)):
    """Multi-company workspaces: the creator becomes its controller."""
    if p.session.execute(select(Company).where(Company.name == b.name)).scalar_one_or_none() is not None:
        raise HTTPException(409, f"a workspace named {b.name!r} already exists")
    co = Company(name=b.name, base_currency=b.base_currency.upper(), is_synthetic=False)
    p.session.add(co)
    p.session.flush()
    p.session.add(Membership(user_id=p.user.id, company_id=co.id, role="controller"))
    return {"id": co.id}


class Member(BaseModel):
    email: str
    role: str


@app.post("/api/companies/{cid}/members")
def add_member(cid: str, b: Member, p: Principal = Depends(principal)):
    need(p, cid, "controller")
    if b.role not in ("controller", "clerk", "auditor", "viewer"):
        raise HTTPException(422, "role must be controller, clerk, auditor or viewer")
    u = p.session.execute(select(User).where(User.email == b.email)).scalar_one_or_none()
    if u is None:
        raise HTTPException(404, "no such user (create it with python -m apps.api.cli create-user)")
    p.session.add(Membership(user_id=u.id, company_id=cid, role=b.role))
    return {"ok": True}


# ---------------------------------------------------------------- agent marketplace
@app.get("/api/agents/catalog")
def agent_catalog():
    """Public: the built-in agents and what a registration may declare. Nothing company-specific."""
    return {"agents": agent_registry.BUILTIN, "tools": list(agent_registry.TOOLS), "proposal_kinds": list(agent_registry.PROPOSAL_KINDS)}


def _agent_out(a: RegisteredAgent) -> dict:
    return {"id": a.id, "name": a.name, "kind": "custom", "summary": a.summary, "proposes": a.proposes, "tools": a.tools,
            "builtin": False, "status": a.status, "owner": a.owner_user_id, "created_at": a.created_at.isoformat()}


@app.get("/api/companies/{cid}/agents")
def list_registered_agents(cid: str, p: Principal = Depends(principal)):
    need(p, cid)
    rows = p.session.execute(select(RegisteredAgent).where(RegisteredAgent.company_id == cid).order_by(RegisteredAgent.created_at.desc())).scalars().all()
    return [_agent_out(a) for a in rows]


class NewAgent(BaseModel):
    name: str
    summary: str
    proposes: list[str] = []
    tools: list[str] = []


@app.post("/api/companies/{cid}/agents", status_code=201)
def register_agent(cid: str, b: NewAgent, p: Principal = Depends(principal)):
    need(p, cid, "controller", "clerk")
    name, summary = b.name.strip(), b.summary.strip()
    if not 2 <= len(name) <= 80:
        raise HTTPException(422, "name must be 2 to 80 characters")
    if not 1 <= len(summary) <= 300:
        raise HTTPException(422, "summary must be 1 to 300 characters")
    bad_kinds = sorted(set(b.proposes) - set(agent_registry.PROPOSAL_KINDS))
    bad_tools = sorted(set(b.tools) - set(agent_registry.TOOLS))
    if bad_kinds or bad_tools:
        raise HTTPException(422, f"unknown proposal kinds {bad_kinds} or read-only tools {bad_tools}; see /api/agents/catalog")
    if name.lower() in {a["name"].lower() for a in agent_registry.BUILTIN}:
        raise HTTPException(409, f"{name!r} is a built-in agent name")
    if p.session.execute(select(RegisteredAgent).where(RegisteredAgent.company_id == cid, RegisteredAgent.name == name)).scalar_one_or_none() is not None:
        raise HTTPException(409, f"an agent named {name!r} is already registered in this workspace")
    a = RegisteredAgent(company_id=cid, name=name, summary=summary, proposes=sorted(set(b.proposes)), tools=sorted(set(b.tools)), owner_user_id=p.user.id)
    p.session.add(a)
    p.session.flush()
    return _agent_out(a)
