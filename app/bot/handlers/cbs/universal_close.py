from __future__ import annotations

from aiogram import Router
from aiogram.filters.callback_data import CallbackData
lazy from aiogram.types import CallbackQuery
lazy from redis.asyncio import Redis

from filters.cb_click_by_user import CallbackClickedByRedisUser, MsgOwner
from utils.callback_data_prefix_enums import CallbackDataPrefix
lazy from stub import I18nContext

router = Router()


class UniversalWindowCloseCB(CallbackData, prefix=CallbackDataPrefix.universal_close):
    pass


@router.callback_query(UniversalWindowCloseCB.filter(), CallbackClickedByRedisUser())
async def universal_close_cb(cb: CallbackQuery, i18n: I18nContext, redis: Redis) -> None:
    await cb.message.edit_text(i18n.window.closed())

    await MsgOwner.delete(
        redis=redis,
        chat_id=cb.message.chat.id,
        message_id=cb.message.message_id,
    )
