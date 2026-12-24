"""Real Postgres: on a brand-new database, `alembic upgrade head` alone creates the LangGraph checkpoint schema, the
library's own setup() then has nothing to do, and autogenerate proposes no DROP of those tables."""
import os
import subprocess
import sys
import uuid

import psycopg
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from core.config import database_url
from core.db.alembic_filters import include_object
from core.db.checkpoint_schema import EXPECTED_VERSION, current_version, require_current
from core.db.models import Base

pytestmark = pytest.mark.integration


@pytest.fixture()
def fresh_db(engine):
    base = make_url(database_url())
    name = f"countersign_ckpt_{uuid.uuid4().hex[:8]}_test"
    admin = psycopg.connect(base.set(database="postgres", drivername="postgresql").render_as_string(hide_password=False), autocommit=True)
    admin.execute(f'create database "{name}"')
    url = base.set(database=name).render_as_string(hide_password=False)
    yield url
    admin.execute(f'drop database "{name}" with (force)')
    admin.close()


def test_alembic_creates_checkpoint_schema_and_setup_is_a_noop(fresh_db):
    env = {**os.environ, "DATABASE_URL": fresh_db}
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    assert current_version(fresh_db) == EXPECTED_VERSION
    require_current(fresh_db)  # verify-only helper passes

    pg = fresh_db.replace("postgresql+psycopg://", "postgresql://", 1)
    def versions():
        with psycopg.connect(pg) as c:
            return sorted(v for (v,) in c.execute("select v from checkpoint_migrations"))
    before = versions()
    with PostgresSaver.from_conn_string(pg) as cp:
        cp.setup()  # the library's runtime path
    assert versions() == before == list(range(EXPECTED_VERSION + 1))  # nothing left for setup() to apply

    eng = create_engine(fresh_db)
    try:
        with eng.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn, opts={"include_object": include_object}), Base.metadata)
    finally:
        eng.dispose()
    assert not [d for d in diff if d[0] in ("remove_table", "remove_index")], diff


def test_require_current_fails_fast_with_the_fix_on_an_unmigrated_database(fresh_db):
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        require_current(fresh_db)
