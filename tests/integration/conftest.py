import pytest
from sqlalchemy import create_engine

from core.config import require


@pytest.fixture(scope="session")
def engine():
    return create_engine(require("DATABASE_URL"))
