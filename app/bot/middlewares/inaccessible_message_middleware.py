from __future__ import annotations

import contextlib
from typing import Any
lazy from collections.abc import Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, InaccessibleMessage, TelegramObject

lazy from stub import I18nContext


class InaccessibleMessageMiddleware(BaseMiddleware):
    """
    Stop callbacks pressed under a message Telegram no longer gives the bot (deleted or too old).

    Such a message has only `chat` and `message_id`: no `edit_text`, no content. Handlers and
    filters assume a real `Message`, so the click is answered here and goes no further.
    Must be an outer middleware: filters run before inner ones.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, CallbackQuery) and isinstance(event.message, InaccessibleMessage):
            i18n: I18nContext = data["i18n"]

            # The click may already be too old to answer; that is not worth an error report
            with contextlib.suppress(TelegramAPIError):
                await event.answer(i18n.message.deprecated(), show_alert=True)

            return None

        return await handler(event, data)
