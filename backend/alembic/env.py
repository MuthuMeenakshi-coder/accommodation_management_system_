from logging.config import fileConfig

import psycopg
from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import create_engine

from app.core.config import settings
from app.database.session import Base
import app.models  # noqa: F401 — registers all SQLAlchemy models


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without a database connection."""

    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations using a live database connection."""

    def _make_connection():
        return psycopg.connect(**settings.DATABASE_CONNECT_ARGS)

    connectable = create_engine(
        "postgresql+psycopg://",
        creator=_make_connection,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
