"""Alembic environment. Connects as the schema owner, never the runtime role."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import MigrationSettings


def run() -> None:
    settings = MigrationSettings()  # type: ignore[call-arg]
    url = settings.migration_database_url.get_secret_value()
    if context.is_offline_mode():
        context.configure(url=url, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url, poolclass=pool.NullPool, connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


run()
