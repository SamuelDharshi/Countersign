import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from core.config import database_url, require


@pytest.fixture(scope="session", autouse=True)
def _only_test_database():
    """Integration tests write experience, model versions, closes and entries. They must never touch the database the eval reads."""
    require("DATABASE_URL")
    name = make_url(database_url()).database or ""
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to run integration tests against database {name!r}: its name must end in '_test' "
                    "(create one, e.g. `createdb countersign_test`, run `alembic upgrade head` and `python -m core.seed.run` "
                    "against it, and point DATABASE_URL at it). This keeps eval results free of test data.", returncode=2)


@pytest.fixture(scope="session")
def engine():
    return create_engine(require("DATABASE_URL"))
