"""Handlers and filters called directly with the fakes from `tests.helpers`."""

from __future__ import annotations

lazy from unittest.mock import MagicMock

import msgspec

from filters.cb_click_by_user import CallbackClickedByRedisUser, MsgOwner
from handlers.cbs.universal_close import UniversalWindowCloseCB, universal_close_cb
from handlers.cmds.start import start_cmd
from tests.helpers import make_callback, make_i18n, make_message, make_redis, make_user
from utils.callback_datas import LanguageWindowCB


async def test_start_answers_and_remembers_the_owner() -> None:
    msg = make_message(text="/start")
    sent = msg.answer.return_value
    i18n, redis = make_i18n(), make_redis()

    await start_cmd(msg, i18n, redis)

    i18n.start.start_text.assert_called_once_with(
        user_mention=msg.from_user.mention_html(), _path="cmds/start.ftl"
    )
    keyboard = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard
    assert [row[0].callback_data for row in keyboard] == [
        LanguageWindowCB().pack(),
        UniversalWindowCloseCB().pack(),
    ]
    # Only the user who called /start may press the buttons of the sent message
    redis.setex.assert_awaited_once()
    stored = redis.setex.await_args.kwargs
    assert stored["name"] == MsgOwner.key(msg.chat.id, sent.message_id)
    assert msgspec.msgpack.decode(stored["value"], type=MsgOwner).owner_id == msg.from_user.id


async def test_close_edits_the_window_and_forgets_the_owner() -> None:
    cb = make_callback(data=UniversalWindowCloseCB().pack())
    i18n, redis = make_i18n(), make_redis()

    await universal_close_cb(cb, i18n, redis)

    cb.message.edit_text.assert_awaited_once_with("<i18n>")
    i18n.window.closed.assert_called_once_with()
    redis.delete.assert_awaited_once_with(MsgOwner.key(cb.message.chat.id, cb.message.message_id))


def owned_by(redis: MagicMock, user_id: int) -> None:
    redis.get.return_value = msgspec.msgpack.encode(MsgOwner(owner_id=user_id))


async def test_owner_may_press_the_buttons() -> None:
    cb, redis = make_callback(), make_redis()
    owned_by(redis, cb.from_user.id)

    assert await CallbackClickedByRedisUser()(cb, make_i18n(), redis) is True
    cb.answer.assert_not_awaited()


async def test_someone_else_gets_an_alert() -> None:
    cb, redis = make_callback(from_user=make_user(7)), make_redis()
    owned_by(redis, 42)

    assert await CallbackClickedByRedisUser()(cb, make_i18n(), redis) is False
    cb.answer.assert_awaited_once_with("❌", show_alert=True)


async def test_forgotten_window_is_marked_deprecated() -> None:
    cb, i18n = make_callback(), make_i18n()

    assert await CallbackClickedByRedisUser()(cb, i18n, make_redis()) is False
    i18n.message.deprecated.assert_called_once_with()
    cb.message.edit_text.assert_awaited_once_with("<i18n>")
