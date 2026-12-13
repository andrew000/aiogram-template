from __future__ import annotations

from typing import TYPE_CHECKING, Self

from storages.repositories.chats import ChatCache, ChatRepository
from storages.repositories.users import UserCache, UserRepository

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from types import TracebackType

    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

type AfterCommitHook = Callable[[], Awaitable[object]]


class UnitOfWork:
    """
    One session and one transaction for a block of work.

    Repositories never commit or open their own sessions. Commit happens on exit
    without exception, then `after_commit` hooks (cache invalidation) run. On exception
    the transaction is rolled back and hooks are dropped.

    Don't call `session.rollback()` inside the block and exit normally: hooks would still
    run for rolled back changes. Raise an exception instead.

    Lives in `storages/`, not `storages/psql/`: the migrations image mounts only the latter.
    """

    session: AsyncSession
    users: UserRepository
    chats: ChatRepository

    def __init__(self, db_pool: async_sessionmaker[AsyncSession], redis: Redis) -> None:
        self._db_pool = db_pool
        self.redis = redis
        self._after_commit: list[AfterCommitHook] = []

    def after_commit(self, hook: AfterCommitHook) -> None:
        self._after_commit.append(hook)

    async def __aenter__(self) -> Self:
        # Connection is acquired lazily on first statement, so cache-only paths cost nothing
        self.session = self._db_pool()
        await self.session.begin()
        self.users = UserRepository(
            session=self.session, cache=UserCache(self.redis), after_commit=self.after_commit
        )
        self.chats = ChatRepository(
            session=self.session, cache=ChatCache(self.redis), after_commit=self.after_commit
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                await self.session.rollback()
                return

            # Block may have already committed/rolled back the transaction explicitly
            if self.session.in_transaction():
                await self.session.commit()

            for hook in self._after_commit:
                await hook()
        finally:
            self._after_commit.clear()
            await self.session.close()


class UnitOfWorkFactory:
    def __init__(self, db_pool: async_sessionmaker[AsyncSession], redis: Redis) -> None:
        self.db_pool = db_pool
        self.redis = redis

    def __call__(self) -> UnitOfWork:
        return UnitOfWork(self.db_pool, self.redis)
