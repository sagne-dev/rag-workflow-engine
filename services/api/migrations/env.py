"""Alembic environment. Connects as the schema owner, never the runtime role."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import MigrationSettings
from app.infrastructure.database.registry import metadata


def run() -> None:
    settings = MigrationSettings()
    url = settings.migration_database_url.get_secret_value()
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url, poolclass=pool.NullPool, connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()


run()
