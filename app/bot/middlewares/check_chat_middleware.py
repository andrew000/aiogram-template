from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramMigrateToChat

from storages.repositories.chats import ChatCache

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aiogram.types import Chat, TelegramObject, Update

    from storages.redis.chat import ChatRD, ChatSettingsRD
    from storages.uow import UnitOfWorkFactory
    from utils.dispatcher_workflow_data import DispatcherWorkflowData

ALLOWED_CHAT_TYPES: frozenset[ChatType] = frozenset(
    (ChatType.GROUP, ChatType.SUPERGROUP),
)


async def _member_count(chat: Chat) -> int:
    try:
        return await chat.get_member_count()
    # Chat is not reachable anymore (bot kicked, chat migrated), keep default count
    except TelegramBadRequest, TelegramForbiddenError, TelegramMigrateToChat:
        return 0


async def _get_chat_model(
    uow_factory: UnitOfWorkFactory, chat: Chat
) -> tuple[ChatRD, ChatSettingsRD]:
    cache = ChatCache(uow_factory.redis)
    chat_model = await cache.get_chat(chat.id)
    chat_settings = await cache.get_settings(chat.id)
    if chat_model and chat_settings:
        return chat_model, chat_settings

    # Telegram call before the transaction: the chat row stays unlocked meanwhile
    member_count = await _member_count(chat)
    async with uow_factory() as uow:
        return await uow.chats.get_or_create(chat, member_count=member_count)


class CheckChatMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: DispatcherWorkflowData,  # type: ignore[override]
    ) -> Any:
        if TYPE_CHECKING:
            assert isinstance(event, Update)

        match event.event_type:
            case "message":
                chat: Chat = data["event_chat"]

                if chat.type in ALLOWED_CHAT_TYPES:
                    if (
                        event.message.migrate_to_chat_id
                        or event.message.group_chat_created
                        or event.message.supergroup_chat_created
                    ):
                        return None

                    if event.message.migrate_from_chat_id:
                        return await handler(event, cast(dict[str, Any], data))

                    data["chat_model"], data["chat_settings"] = await _get_chat_model(
                        data["uow_factory"], chat
                    )

            case "callback_query" | "my_chat_member" | "chat_member":
                chat: Chat = data["event_chat"]

                if chat.type in ALLOWED_CHAT_TYPES:
                    data["chat_model"], data["chat_settings"] = await _get_chat_model(
                        data["uow_factory"], chat
                    )

            case _:
                pass

        return await handler(event, cast(dict[str, Any], data))
