"""Alembic environment: async engine on the direct (unpooled) database URL.

Migrations never go through a transaction-mode pooler, so DATABASE_URL_UNPOOLED is used; it
defaults to DATABASE_URL. Online runs wait up to MIGRATE_CONNECT_TIMEOUT_SECONDS for the
database to accept connections (a container still starting, a serverless database waking up).
"""

import asyncio

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.shared.config import asyncpg_connection, get_settings
from app.shared.db.base import Base
from app.shared.db.engine import CONNECT_TIMEOUT_SECONDS, wait_for_database
from app.shared.logging import configure_logging

MIGRATE_CONNECT_TIMEOUT_SECONDS = 60

target_metadata = Base.metadata


def _database() -> tuple[str, dict[str, object]]:
    url = get_settings().database_url_unpooled.get_secret_value()
    return asyncpg_connection(url)  # direct connection: no pooler settings


def run_migrations_offline() -> None:
    url, _ = _database()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_sync(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    url, connect_args = _database()
    engine = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args | {"timeout": CONNECT_TIMEOUT_SECONDS},
    )
    try:
        await wait_for_database(engine, timeout=MIGRATE_CONNECT_TIMEOUT_SECONDS)
        async with engine.connect() as connection:
            await connection.run_sync(_run_sync)
    finally:
        await engine.dispose()


configure_logging()
if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
