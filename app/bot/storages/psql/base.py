from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

if TYPE_CHECKING:
    from settings import Settings


class Base(DeclarativeBase):
    def __repr__(self) -> str:
        values = ", ".join(
            [
                f"{column.name}={getattr(self, column.name)}"
                for column in self.__table__.columns.values()
            ],
        )
        return f"{self.__tablename__}({values})"


# Postgres runs with `max_connections = 100` by default, shared with migrations and manual
# `psql`: the pool must stay well below it. A session that finds the pool exhausted waits
# (`pool_timeout`, 30 s) instead of opening a connection the server would refuse
DB_POOL_SIZE = 50
DB_POOL_MAX_OVERFLOW = 20


def create_db_pool(
    settings: Settings, is_migration: bool = False
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(
        settings.psql_dsn(is_migration=is_migration),
        echo=settings.dev,
        pool_size=DB_POOL_SIZE,
        max_overflow=DB_POOL_MAX_OVERFLOW,
        # A pooled connection dies with a Postgres restart (deploy, container recreate) and
        # the next update using it fails with "connection is closed": check it on checkout
        pool_pre_ping=True,
    )

    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def close_db_pool(engine: AsyncEngine) -> None:
    await engine.dispose()
