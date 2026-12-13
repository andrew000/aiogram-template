from __future__ import annotations

from typing import Any
lazy from collections.abc import Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Update
lazy from aiogram.types import TelegramObject

from utils.log_context import log_context, update_log_context


class LogContextMiddleware(BaseMiddleware):
    """
    Puts `update_id`, `event_type`, `user_id`, `chat_id` into every log line of the update.

    `ErrorsMiddleware` is registered by aiogram before any user middleware, so it is outside
    this one: `errors_handler` binds the same context itself.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Update):
            return await handler(event, data)

        with log_context(update_log_context(event)):
            return await handler(event, data)
