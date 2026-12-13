"""`UnitOfWork` commits, rolls back and runs cache hooks only after a commit."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from storages.repositories import ChatRepository, UserRepository
from storages.uow import UnitOfWorkFactory


def make_factory() -> tuple[MagicMock, UnitOfWorkFactory]:
    session = MagicMock()
    session.begin = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.in_transaction = MagicMock(return_value=True)
    return session, UnitOfWorkFactory(db_pool=MagicMock(return_value=session), redis=MagicMock())


async def test_commit_then_hooks() -> None:
    session, factory = make_factory()
    calls: list[str] = []

    async def hook() -> None:
        session.commit.assert_awaited_once()
        calls.append("hook")

    async with factory() as uow:
        uow.after_commit(hook)
        session.commit.assert_not_awaited()

    assert calls == ["hook"]
    session.close.assert_awaited_once()


async def test_exception_rolls_back_and_drops_hooks() -> None:
    session, factory = make_factory()
    hook = AsyncMock()

    async def fail_after_hook() -> None:
        async with factory() as uow:
            uow.after_commit(hook)
            msg = "boom"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="boom"):
        await fail_after_hook()

    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()
    hook.assert_not_awaited()
    session.close.assert_awaited_once()


async def test_explicitly_finished_transaction_is_not_committed_twice() -> None:
    session, factory = make_factory()
    session.in_transaction.return_value = False

    async with factory():
        pass

    session.commit.assert_not_awaited()


async def test_borrowed_session_refuses_cache_changes() -> None:
    users = UserRepository.from_session(MagicMock())
    chats = ChatRepository.from_session(MagicMock())

    with pytest.raises(RuntimeError, match="UnitOfWork"):
        await users.set_language(1, "en")
    with pytest.raises(RuntimeError, match="UnitOfWork"):
        await chats.update_settings(1, language_code="en")
    with pytest.raises(RuntimeError, match="UnitOfWork"):
        _ = users.cache
