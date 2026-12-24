from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from typing import Any, TypeVar

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from core.config import database_url


@lru_cache
def get_engine() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True, future=True)


@contextmanager
def session_scope():
    s = sessionmaker(bind=get_engine(), expire_on_commit=False)()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def new_session(engine: Engine | None = None) -> Session:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)()


T = TypeVar("T")


def must_get(s: Session, model: type[T], ident: Any) -> T:
    """session.get() that raises a clear error instead of returning None, for rows that must exist."""
    obj = s.get(model, ident)
    if obj is None:
        raise LookupError(f"{model.__name__} {ident!r} not found")
    return obj
