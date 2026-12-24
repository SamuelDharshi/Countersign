"""FR-19: close report exports (trial balance, variance commentary, exceptions log) as CSV and PDF. Reads only; numbers come from posted ledger rows."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import Account, CloseRun, JournalEntry, JournalLine, Payment
from core.tools.ledger_read import period_bounds


def trial_balance(s: Session, company_id: str, period: str) -> list[dict]:
    a, b = period_bounds(period)
    names = {x.code: x.name for x in s.scalars(select(Account).where(Account.company_id == company_id))}
    agg: dict[str, list[Decimal]] = {}
    q = select(JournalLine).join(JournalEntry).where(JournalEntry.company_id == company_id, JournalEntry.status == "posted", JournalEntry.entry_date.between(a, b))
    for ln in s.scalars(q):
        d = agg.setdefault(ln.account_code, [Decimal(0), Decimal(0)])
        d[0] += ln.debit
        d[1] += ln.credit
    rows = [{"account": c, "name": names.get(c, "?"), "debit": str(v[0]), "credit": str(v[1]), "balance": str(v[0] - v[1])} for c, v in sorted(agg.items())]
    return rows


def variance_commentary(s: Session, company_id: str, run_id: str | None) -> list[dict]:
    q = select(CloseRun).where(CloseRun.company_id == company_id, CloseRun.status == "done").order_by(CloseRun.started_at.desc())
    run = s.get(CloseRun, run_id) if run_id else s.scalars(q).first()
    return list((((run.stats or {}).get("nodes") or {}).get("variance") or {}).get("notes", [])) if run else []


def exceptions_log(s: Session, company_id: str) -> list[dict]:
    out = []
    models: tuple[tuple[str, Any], ...] = (("journal_entry", JournalEntry), ("payment", Payment))
    for typ, m in models:
        for o in s.scalars(select(m).where(m.company_id == company_id, m.status.in_(("escalated", "blocked"))).order_by(m.created_at)):
            v = o.gate_verdict or {}
            out.append({"type": typ, "id": o.id, "status": o.status, "origin": o.instruction_source_kind, "rules": ",".join(v.get("rule_ids", [])), "reasons": " | ".join(v.get("reasons", []))})
    return out


def to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    b = io.StringIO()
    w = csv.DictWriter(b, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows({k: (";".join(map(str, v)) if isinstance(v, list) else v) for k, v in r.items()} for r in rows)
    return b.getvalue()


def to_pdf(title: str, rows: list[dict], note: str = "") -> bytes:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    buf = io.BytesIO()
    st = getSampleStyleSheet()
    body = [Paragraph(title, st["Title"])]
    if note:
        body.append(Paragraph(note, st["Italic"]))
    body.append(Spacer(1, 12))
    if rows:
        cols = list(rows[0])
        cell = st["BodyText"]
        data = [cols] + [[Paragraph(str(";".join(map(str, r[c])) if isinstance(r[c], list) else r[c])[:400], cell) for c in cols] for r in rows]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), "#eeeeee"), ("GRID", (0, 0), (-1, -1), 0.25, "#999999"), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        body.append(t)
    else:
        body.append(Paragraph("No rows.", st["Normal"]))
    SimpleDocTemplate(buf, pagesize=landscape(A4)).build(body)
    return buf.getvalue()
