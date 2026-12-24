from alembic import context
from sqlalchemy import create_engine

from core.config import database_url
from core.db.alembic_filters import include_object
from core.db.models import Base

target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = create_engine(database_url())
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
