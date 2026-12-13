from __future__ import annotations

import pytest
from aiogram.enums import ChatType

from storages.psql import UserModel
from storages.redis.user import UserRD, UserSettingsRD
lazy from tests.integration.conftest import Env

pytestmark = pytest.mark.integration


async def test_get_or_create_caches_after_commit(env: Env) -> None:
    user = env.tg_user()

    async with env.uow_factory() as uow:
        user_model, _ = await uow.users.get_or_create(
            user, env.tg_chat(user.id, type_=ChatType.PRIVATE)
        )
        # Hooks run after commit, not inside the block
        assert await UserRD.get(env.redis, user.id) is None

    assert user_model.pm_active is True
    assert await UserRD.get(env.redis, user.id) == user_model
    assert await UserSettingsRD.get(env.redis, user.id) is not None


async def test_username_moves_to_the_new_owner(env: Env) -> None:
    username = env.unique_username()
    old, new = env.tg_user(username=username), env.tg_user(username=username)

    async with env.uow_factory() as uow:
        await uow.users.get_or_create(old, None)
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(new, None)

    async with env.db_pool() as session:
        assert (await session.get(UserModel, old.id)).username is None  # type: ignore[union-attr]
        assert (await session.get(UserModel, new.id)).username == username  # type: ignore[union-attr]


async def test_rollback_keeps_cache(env: Env) -> None:
    user = env.tg_user()
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(user, None)

    async def fail_after_write() -> None:
        async with env.uow_factory() as uow:
            await uow.users.set_language(user.id, "uk")
            msg = "boom"
            raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="boom"):
        await fail_after_write()

    cached = await UserSettingsRD.get(env.redis, user.id)
    assert cached is not None
    assert cached.language_code == "en"
    async with env.uow_factory() as uow:
        assert (await uow.users.get_settings(user.id)).language_code == "en"  # type: ignore[union-attr]


async def test_set_language_drops_cache(env: Env) -> None:
    user = env.tg_user()
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(user, None)

    async with env.uow_factory() as uow:
        await uow.users.set_language(user.id, "uk")

    assert await UserSettingsRD.get(env.redis, user.id) is None
    async with env.uow_factory() as uow:
        assert (await uow.users.get_settings(user.id)).language_code == "uk"  # type: ignore[union-attr]


async def test_set_pm_active(env: Env) -> None:
    user = env.tg_user()
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(user, None)

    async with env.uow_factory() as uow:
        updated = await uow.users.set_pm_active(user.id, is_active=True)
        unknown = await uow.users.set_pm_active(env.new_user_id(), is_active=True)

    assert updated is not None
    assert updated.pm_active is True
    assert await UserRD.get(env.redis, user.id) == updated
    assert unknown is None


async def test_set_banned(env: Env) -> None:
    user = env.tg_user()
    async with env.uow_factory() as uow:
        await uow.users.get_or_create(user, None)

    async with env.uow_factory() as uow:
        assert await uow.users.set_banned(user.id, is_banned=True) is True
        assert await uow.users.set_banned(env.new_user_id(), is_banned=True) is False

    async with env.uow_factory() as uow:
        assert (await uow.users.get_settings(user.id)).is_banned is True  # type: ignore[union-attr]
