"""Toasts, alerts and payment errors never show message markup, whatever a handler answers."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest
from aiogram.methods import AnswerCallbackQuery, AnswerPreCheckoutQuery, SendMessage

from middlewares.plain_answer_middleware import PlainAnswerMiddleware, plain_text


async def _send(method: object) -> object:
    make_request = AsyncMock()
    await PlainAnswerMiddleware()(make_request, Mock(), method)  # type: ignore[arg-type]
    (_, sent) = make_request.await_args.args
    return sent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('<tg-emoji emoji-id="5447644880824181073">⚠️</tg-emoji> Outdated', "⚠️ Outdated"),
        ("<b>Bold</b> and <i>italic</i>", "Bold and italic"),
        ('<a href="https://example.com">link</a>', "link"),
        ("Tom &amp; Jerry &lt;3", "Tom & Jerry <3"),
        ("1 < 2 > 0", "1 < 2 > 0"),
        ("Plain", "Plain"),
    ],
)
def test_markup_is_removed(text: str, expected: str) -> None:
    assert plain_text(text) == expected


async def test_alert_is_sent_without_markup() -> None:
    method = AnswerCallbackQuery(callback_query_id="1", text="<b>Outdated</b>", show_alert=True)
    assert (await _send(method)).text == "Outdated"  # type: ignore[attr-defined]


async def test_payment_error_is_sent_without_markup() -> None:
    method = AnswerPreCheckoutQuery(pre_checkout_query_id="1", ok=False, error_message="<b>No</b>")
    assert (await _send(method)).error_message == "No"  # type: ignore[attr-defined]


async def test_messages_keep_markup() -> None:
    method = SendMessage(chat_id=1, text="<b>Bold</b>")
    assert (await _send(method)).text == "<b>Bold</b>"  # type: ignore[attr-defined]
