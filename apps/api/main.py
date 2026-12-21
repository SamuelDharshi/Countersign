from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.auth import Principal, db, make_token, need, principal, verify_password
from core import audit
from core.config import validate_or_exit
from core.db.models import CloseRun, Company, JournalEntry, Membership, Payment, SourceDocument, User
from core.gate.service import GateError, decide
from core.learning import experience
from core.proposals import ProposalIn
from core.trace import replay as tr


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
    obj = p.session.get(Payment if typ == "payment" else JournalEntry, sid)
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
    obj = p.session.get(Payment if typ == "payment" else JournalEntry, sid)
    if obj is None or obj.company_id != cid:
        raise HTTPException(404, "not found")
    return {"experience_id": experience.record(p.session, obj, typ, "miss", "fraud", b.reason).id}


# ---------------------------------------------------------------- ledger + audit (FR-16)
@app.get("/api/companies/{cid}/entries")
def entries(cid: str, status: str | None = None, p: Principal = Depends(principal)):
    need(p, cid)
    out = []
    for typ, m in (("journal_entry", JournalEntry), ("payment", Payment)):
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
    threading.Thread(target=work, daemon=True).start()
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
    threading.Thread(target=lambda: run_close(cid, new.period, run_id=new.id, completed=kept), daemon=True).start()
    return {"new_run_id": new.id, "kept_nodes": kept, **plan}
