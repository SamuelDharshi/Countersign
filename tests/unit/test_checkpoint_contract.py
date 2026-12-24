"""Contract with langgraph-checkpoint-postgres: Alembic revision 0006 freezes the SQL the library runs in setup().
If the library ships a new statement, this fails and says what to do. Pure logic, no database."""
import importlib.util
from pathlib import Path

from langgraph.checkpoint.postgres.base import BasePostgresSaver

REV = Path("migrations/versions/0006_langgraph_checkpoint_schema.py")


def _frozen() -> list[str]:
    spec = importlib.util.spec_from_file_location("rev0006", REV)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FROZEN_STATEMENTS


def test_frozen_sql_is_exactly_what_the_installed_library_runs():
    norm = lambda xs: [" ".join(x.split()) for x in xs]  # noqa: E731 (whitespace is not semantics)
    lib = norm(BasePostgresSaver.MIGRATIONS)
    frozen = norm(_frozen())
    assert frozen == lib, (
        f"langgraph-checkpoint-postgres now has {len(lib)} migration statements but revision 0006 froze {len(frozen)} "
        "(or the SQL differs). Add a NEW Alembic revision that applies the new statements and records their versions in "
        "checkpoint_migrations (never edit 0006), then update this test. See FEEDBACK.md.")


def test_concurrent_index_statements_are_handled_outside_a_transaction():
    # CREATE INDEX CONCURRENTLY cannot run in a transaction block; the revision must use autocommit_block for them.
    assert any("CONCURRENTLY" in s for s in _frozen())
    assert "autocommit_block" in REV.read_text(encoding="utf-8")
