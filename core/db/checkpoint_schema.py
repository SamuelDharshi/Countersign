"""Verify (never create) the LangGraph checkpoint schema. Alembic revision 0006 owns it; see FEEDBACK.md."""
from __future__ import annotations

from langgraph.checkpoint.postgres.base import BasePostgresSaver
from sqlalchemy import create_engine, text

EXPECTED_VERSION = len(BasePostgresSaver.MIGRATIONS) - 1


def current_version(url: str) -> int:
    eng = create_engine(url)
    try:
        with eng.connect() as c:
            if c.execute(text("select to_regclass('public.checkpoint_migrations')")).scalar() is None:
                return -1
            v = c.execute(text("select coalesce(max(v), -1) from checkpoint_migrations")).scalar()
            return -1 if v is None else int(v)
    finally:
        eng.dispose()


def require_current(url: str) -> None:
    """Fail fast with the fix, instead of silently creating schema at runtime."""
    have = current_version(url)
    if have < EXPECTED_VERSION:
        raise RuntimeError(
            f"LangGraph checkpoint schema is at version {have}, this build needs {EXPECTED_VERSION}. "
            "Run: alembic upgrade head (the schema is owned by migration 0006, not created at runtime). See FEEDBACK.md.")
