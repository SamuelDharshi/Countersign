"""Real Postgres + the real FY24Q3->Q4 Oklahoma GL format change. The repair proposer is a human-authored DSL program
(provenance 'human'): the LLM proposer is exercised in tests/integration/test_llm.py once a key is set."""
import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.db.models import Company, Quarantine, Skill
from core.drift import dsl
from core.drift.contract import learn_contract
from core.drift.feed import active_skill, fingerprint, ingest_feed, last_known_good, register_contract
from core.drift.repair import repair_quarantine
from tests.unit.test_drift import KEY, RENAMES, load

pytestmark = pytest.mark.integration


def test_quarantine_serves_last_known_good_then_admitted_skill_repairs_next_occurrence(engine):
    src = f"ok_gl_{secrets.token_hex(3)}"
    q2, q3, q4, q25 = (load(f"ledger_fy24_qtr{n}.csv", 3000) if n else load("ledger_fy25_qtr1.csv", 3000) for n in (2, 3, 4, 0))
    with Session(engine) as s, s.begin():
        co = s.execute(select(Company).where(Company.is_synthetic)).scalars().first()
        register_contract(s, learn_contract(src, [q2, q3], required=KEY), {"learned_from": ["fy24q2", "fy24q3"]})
        assert ingest_feed(s, co.id, src, q3).status == "good"

        r = ingest_feed(s, co.id, src, q4)                       # the real format change
        assert r.status == "quarantined" and r.stale and r.served_rows == q3 and r.quarantine_id
        assert last_known_good(s, co.id, src).rows == q3         # downstream still sees last-known-good, never the drifted data

        quar = s.get(Quarantine, r.quarantine_id)
        from core.drift.feed import active_contract
        status, reasons = repair_quarantine(s, quar, src, q4[:500], [q4[500:1500], q4[1500:]], r.violations, active_contract(s, src),
                                            proposer=lambda *_: RENAMES, proposed_by="human")
        assert status == "repaired", reasons
        sk = active_skill(s, src, fingerprint(q4))
        assert sk and sk.provenance["proposed_by"] == "human" and sk.admission["ok"]

        again = ingest_feed(s, co.id, src, q4)                   # same format change recurs: the admitted skill repairs it unattended
        assert again.status == "repaired" and again.skill_id == sk.id and not again.stale
        assert {"AGENCYNBR", "POSTED_TOTAL_AMT"} <= set(again.served_rows[0])

        assert ingest_feed(s, co.id, src, q25).status == "good"  # revert in FY25Q1 raises no false alarm

        bad = dsl.parse_program({"ops": [{"op": "rename", "from": "BUSINESS_UNIT", "to": "AGENCYNBR"}]})
        quar2 = Quarantine(company_id=co.id, source_name=src, reason="x", violations=[])
        s.add(quar2)
        s.flush()
        status, reasons = repair_quarantine(s, quar2, src, q4[:500], [q4[500:1500]], r.violations, active_contract(s, src), proposer=lambda *_: bad)
        assert status == "escalated" and any("conflicting skill" in x or "still violates" in x for x in reasons)
        assert s.scalar(select(Skill).where(Skill.source_name == src, Skill.status == "rejected")) is not None
