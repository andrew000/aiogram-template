from __future__ import annotations

from typing import Any
lazy from collections.abc import Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.dispatcher.flags import get_flag
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message, ReactionTypeEmoji
lazy from aiogram.types import TelegramObject

from storages.repositories.users import UserCache
lazy from storages.redis.user import UserSettingsRD
lazy from storages.uow import UnitOfWorkFactory


async def _get_settings(data: dict[str, Any], user_id: int) -> UserSettingsRD | None:
    """Get settings from cache, otherwise from DB (cache is not filled)."""
    if settings := await UserCache(data["redis"]).get_settings(user_id):
        return settings

    uow_factory: UnitOfWorkFactory = data["uow_factory"]
    async with uow_factory() as uow:
        return await uow.users.get_settings(user_id)


class CheckBanMiddleware(BaseMiddleware):
    """
    Drop updates from banned users for handlers flagged with `check_ban`.

    `check_reply_ban` also drops a message replying to a banned user (commands aimed at them).

    ```python
    @router.message(Command("pay"), flags={"check_ban": True, "check_reply_ban": True})
    ```
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, ChatMemberUpdated):
            return await handler(event, data)

        if get_flag(data, "check_ban", default=False):
            user_settings: UserSettingsRD | None = data.get("user_settings")
            if not user_settings:
                user_settings = await _get_settings(data, data["event_from_user"].id)

            if user_settings and user_settings.is_banned:
                if isinstance(event, Message):
                    await event.react(reaction=[ReactionTypeEmoji(emoji="👎")])
                elif isinstance(event, CallbackQuery):
                    await event.answer("🚫 You are banned!", show_alert=True)
                return None

        if (
            get_flag(data, "check_reply_ban", default=False)
            and isinstance(event, Message)
            and event.reply_to_message
            and event.reply_to_message.from_user
        ):
            reply_settings = await _get_settings(data, event.reply_to_message.from_user.id)
            if reply_settings and reply_settings.is_banned:
                await event.react(reaction=[ReactionTypeEmoji(emoji="👎")])
                return None

        return await handler(event, data)
