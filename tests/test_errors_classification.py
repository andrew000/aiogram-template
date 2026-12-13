from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage

from errors.errors_classification import ChatNotFoundError, resolve_exception

METHOD = SendMessage(chat_id=1, text="x")


def test_known_message_is_classified() -> None:
    error = TelegramBadRequest(method=METHOD, message=ChatNotFoundError.message)

    resolved = resolve_exception(error)

    assert isinstance(resolved, ChatNotFoundError)
    assert resolved.method is METHOD


def test_unknown_message_is_returned_as_is() -> None:
    error = TelegramBadRequest(method=METHOD, message="Bad Request: something new")

    assert resolve_exception(error) is error
