from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from uuid import uuid7
lazy from collections.abc import AsyncIterator

import pytest
from aiogram.enums import ChatType
from aiogram.types import Chat, User
from sqlalchemy import delete, text
lazy from redis.asyncio import Redis
lazy from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from storages.psql import ChatModel, ChatSettingsModel, UserModel, close_db_pool, create_db_pool
from storages.redis.chat import ChatRD, ChatSettingsRD
from storages.redis.user import UserRD, UserSettingsRD
from storages.uow import UnitOfWorkFactory

# Lazy: `Settings` reads the environment on import, unit tests run without `.env`
lazy from settings import Settings


@dataclass(slots=True)
class Env:
    """Real Postgres + Redis from the dev stack, unique ids, cleanup after the test."""

    engine: AsyncEngine
    db_pool: async_sessionmaker[AsyncSession]
    redis: Redis
    _base: int
    _seq: count[int] = field(default_factory=lambda: count(1))
    user_ids: set[int] = field(default_factory=set)
    chat_ids: set[int] = field(default_factory=set)

    @property
    def uow_factory(self) -> UnitOfWorkFactory:
        return UnitOfWorkFactory(db_pool=self.db_pool, redis=self.redis)

    def new_user_id(self) -> int:
        user_id = self._base + next(self._seq)
        self.user_ids.add(user_id)
        return user_id

    def new_chat_id(self) -> int:
        chat_id = -(self._base + next(self._seq))
        self.chat_ids.add(chat_id)
        return chat_id

    def tg_user(self, user_id: int | None = None, *, username: str | None = None) -> User:
        return User(
            id=user_id if user_id is not None else self.new_user_id(),
            is_bot=False,
            first_name="Test",
            username=username,
        )

    def tg_chat(self, chat_id: int | None = None, *, type_: str = ChatType.SUPERGROUP) -> Chat:
        if chat_id is None:
            chat_id = self.new_chat_id()
        self.chat_ids.add(chat_id)
        return Chat(id=chat_id, type=type_, title=f"Chat {chat_id}")

    def unique_username(self) -> str:
        return f"t{self._base}_{next(self._seq)}"

    async def cleanup(self) -> None:
        async with self.db_pool() as session, session.begin():
            if self.chat_ids:
                # `chats_settings.id` has no `ON DELETE CASCADE`
                await session.execute(
                    delete(ChatSettingsModel).where(ChatSettingsModel.id.in_(self.chat_ids))
                )
                await session.execute(delete(ChatModel).where(ChatModel.id.in_(self.chat_ids)))
            if self.user_ids:
                await session.execute(delete(UserModel).where(UserModel.id.in_(self.user_ids)))

        for user_id in self.user_ids:
            await UserRD.delete(self.redis, user_id)
            await UserSettingsRD.delete(self.redis, user_id)
        for chat_id in self.chat_ids:
            await ChatRD.delete(self.redis, chat_id)
            await ChatSettingsRD.delete(self.redis, chat_id)


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    settings = Settings()
    engine, db_pool = create_db_pool(settings)
    redis = await settings.redis_dsn()

    async with engine.connect() as connection:
        if not await connection.scalar(text("SELECT to_regclass('alembic_version') IS NOT NULL")):
            pytest.fail("Database has no schema: run `just upgrade-revision head` first")

    # Telegram ids are < 2**53; keep test ids far from real ones and unique per test
    environment = Env(
        engine=engine,
        db_pool=db_pool,
        redis=redis,
        _base=9_000_000_000_000 + (uuid7().int % 1_000_000) * 1_000,
    )
    try:
        yield environment
    finally:
        await environment.cleanup()
        await redis.aclose()
        await close_db_pool(engine)
