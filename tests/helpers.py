"""
Fakes for calling handlers and filters directly, without a dispatcher or Telegram.

    msg = make_message(text="/start")
    await start_cmd(msg, make_i18n(), make_redis())
    msg.answer.assert_awaited_once()
"""

from __future__ import annotations

from itertools import count
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Chat, Message, User

USER_ID = 42
CHAT_ID = 42
BOT_ID = 1

_message_ids = count(1)


class I18nStub(MagicMock):
    """
    Render any key path to `"<i18n>"` and record its calls.

        i18n.start.start_text.assert_called_once_with(user_mention=..., _path="cmds/start.ftl")
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.return_value = "<i18n>"

    def _get_child_mock(self, **kwargs: Any) -> I18nStub:
        return I18nStub(**kwargs)


def make_i18n(locale: str = "en") -> I18nStub:
    i18n = I18nStub()
    i18n.locale = locale
    i18n.set_locale = AsyncMock()
    return i18n


def make_redis() -> MagicMock:
    """Redis whose commands are `AsyncMock`s: `get` finds nothing unless told otherwise."""
    redis = MagicMock()
    for command in ("get", "set", "setex", "delete", "ping"):
        setattr(redis, command, AsyncMock(return_value=None))
    return redis


def make_user(
    user_id: int = USER_ID, *, first_name: str = "Test", username: str | None = None
) -> User:
    return User(id=user_id, is_bot=False, first_name=first_name, username=username)


def make_chat(chat_id: int = CHAT_ID, *, type_: str = ChatType.PRIVATE) -> Chat:
    return Chat(id=chat_id, type=type_)


def make_message(
    *,
    text: str | None = None,
    from_user: User | None = None,
    chat: Chat | None = None,
    message_id: int | None = None,
) -> Mock:
    """
    Build a `Message` with awaitable `answer`, `reply`, `edit_text`, `edit_caption`, `delete`.

    `answer` and `reply` return the bot's message, as Telegram does: `msg.answer.return_value`.
    """
    msg = Mock(spec=Message)
    msg.message_id = message_id if message_id is not None else next(_message_ids)
    msg.from_user = from_user if from_user is not None else make_user()
    msg.chat = chat if chat is not None else make_chat(msg.from_user.id)
    msg.text = text
    msg.caption = None

    if msg.from_user.id != BOT_ID:
        sent = make_message(from_user=make_user(BOT_ID, first_name="Bot"), chat=msg.chat)
        msg.answer = AsyncMock(return_value=sent)
        msg.reply = AsyncMock(return_value=sent)
    for method in ("edit_text", "edit_caption", "edit_reply_markup", "delete"):
        setattr(msg, method, AsyncMock())
    return msg


def make_callback(
    *, data: str = "", from_user: User | None = None, message: Mock | None = None
) -> Mock:
    """Build a `CallbackQuery` with awaitable `answer`, under `message` (the bot's by default)."""
    from_user = from_user if from_user is not None else make_user()
    if message is None:
        message = make_message(
            text="<i18n>",
            from_user=make_user(BOT_ID, first_name="Bot"),
            chat=make_chat(from_user.id),
        )

    cb = Mock(spec=CallbackQuery)
    cb.id = "1"
    cb.data = data
    cb.from_user = from_user
    cb.message = message
    cb.answer = AsyncMock()
    return cb
