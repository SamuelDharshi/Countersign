from alembic import context
from sqlalchemy import create_engine

from core.config import database_url
from core.db.models import Base

target_metadata = Base.metadata


def _include(obj, name, type_, reflected, compare_to):  # noqa: ANN001
    """LangGraph's checkpoint tables are created at runtime by PostgresSaver.setup(); Alembic must not manage or drop them."""
    return not (type_ == "table" and name.startswith("checkpoint")) and not (type_ == "index" and name.startswith("checkpoint"))


def run_migrations_online() -> None:
    engine = create_engine(database_url())
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True, include_object=_include)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
