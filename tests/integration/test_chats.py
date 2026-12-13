from __future__ import annotations

import pytest
from aiogram.enums import ChatType

from storages.psql import ChatModel, ChatSettingsModel
from storages.redis.chat import ChatRD, ChatSettingsRD
lazy from tests.integration.conftest import Env

pytestmark = pytest.mark.integration


async def test_get_or_create_caches_after_commit(env: Env) -> None:
    chat = env.tg_chat()

    async with env.uow_factory() as uow:
        chat_model, chat_settings = await uow.chats.get_or_create(chat, member_count=3)

    assert await ChatRD.get(env.redis, chat.id) == chat_model
    assert await ChatSettingsRD.get(env.redis, chat.id) == chat_settings


async def test_update_settings_caches_new_row(env: Env) -> None:
    chat = env.tg_chat()
    async with env.uow_factory() as uow:
        await uow.chats.get_or_create(chat, member_count=1)

    async with env.uow_factory() as uow:
        updated = await uow.chats.update_settings(chat.id, language_code="uk")

    assert updated.language_code == "uk"
    assert await ChatSettingsRD.get(env.redis, chat.id) == updated


async def test_migrate_replaces_placeholder_supergroup(env: Env) -> None:
    group = env.tg_chat(type_=ChatType.GROUP)
    supergroup = env.tg_chat(type_=ChatType.SUPERGROUP)
    async with env.uow_factory() as uow:
        await uow.chats.get_or_create(group, member_count=3)
    # Registered by a concurrent update before the migration message arrived
    async with env.uow_factory() as uow:
        await uow.chats.get_or_create(supergroup, member_count=3)
        await uow.chats.update_settings(supergroup.id, language_code="uk")

    async with env.uow_factory() as uow:
        assert await uow.chats.migrate(group.id, supergroup.id) is True

    async with env.db_pool() as session:
        row = await session.get(ChatModel, supergroup.id)
        assert row is not None
        assert row.chat_type == ChatType.SUPERGROUP
        assert row.migrate_from_chat_id == group.id
        assert await session.get(ChatModel, group.id) is None
        # Group's settings moved along with it; placeholder's are gone
        settings = await session.get(ChatSettingsModel, supergroup.id)
        assert settings is not None
        assert settings.language_code == "en"
    for chat_id in (group.id, supergroup.id):
        assert await ChatRD.get(env.redis, chat_id) is None
        assert await ChatSettingsRD.get(env.redis, chat_id) is None


async def test_migrate_unknown_group(env: Env) -> None:
    async with env.uow_factory() as uow:
        assert await uow.chats.migrate(env.new_chat_id(), env.new_chat_id()) is False
