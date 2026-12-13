"""
Answers that Telegram shows as they are go out as plain text.

A toast or an alert under a button and the error of a refused payment have no markup. The
locales are written for messages and are full of it, most of it hidden in terms like
`{ -warn-emoji }` (`<tg-emoji emoji-id="...">⚠️</tg-emoji>`), and the user would read the tags.
Every such answer passes here on its way to Telegram, so no handler has to remember which of
its texts is safe.
"""

from __future__ import annotations

import html
import re
from typing import Final

from aiogram.methods import AnswerCallbackQuery, AnswerPreCheckoutQuery, AnswerShippingQuery
lazy from aiogram import Bot
lazy from aiogram.client.session.middlewares.base import NextRequestMiddlewareType
lazy from aiogram.methods import Response, TelegramMethod
lazy from aiogram.methods.base import TelegramType

# A tag starts with a letter or a slash: "1 < 2 > 0" is not markup
_TAG: Final[re.Pattern[str]] = re.compile(r"</?[a-zA-Z][^<>]*>")


def plain_text(text: str) -> str:
    """Turn a text written for a Telegram message into the text a user would read."""
    return html.unescape(_TAG.sub("", text))


class PlainAnswerMiddleware:
    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        if isinstance(method, AnswerCallbackQuery) and method.text:
            method.text = plain_text(method.text)
        elif (
            isinstance(method, (AnswerPreCheckoutQuery, AnswerShippingQuery))
            and method.error_message
        ):
            method.error_message = plain_text(method.error_message)

        return await make_request(bot, method)
