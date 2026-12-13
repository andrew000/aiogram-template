from typing import TypedDict
lazy from collections.abc import Awaitable, Callable

lazy from aiogram.types import Chat, User
lazy from aiohttp.web import AppRunner
lazy from redis.asyncio import Redis
lazy from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

lazy from settings import Settings
lazy from storages.redis.chat import ChatRD, ChatSettingsRD
lazy from storages.redis.user import UserRD, UserSettingsRD
lazy from storages.uow import UnitOfWorkFactory


class DispatcherWorkflowData(TypedDict, total=False):
    # Aiogram built-in workflow data
    event_chat: Chat
    event_from_user: User

    # Custom workflow data
    chat_model: ChatRD
    chat_settings: ChatSettingsRD
    # Raw pool for startup code only; handlers use `uow_factory`
    db_pool: async_sessionmaker[AsyncSession]
    db_pool_closer: Callable[[], Awaitable[None]]
    developer_id: int
    health_runner: AppRunner
    redis: Redis
    settings: Settings
    uow_factory: UnitOfWorkFactory
    reply_user_model: UserRD
    reply_user_settings: UserSettingsRD
    user_model: UserRD
    user_settings: UserSettingsRD
