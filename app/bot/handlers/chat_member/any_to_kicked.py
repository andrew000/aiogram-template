from __future__ import annotations

from aiogram import Router
from aiogram.filters import KICKED, ChatMemberUpdatedFilter
lazy from aiogram.types import ChatMemberUpdated
lazy from redis.asyncio.client import Redis

from storages.redis.chat_member import RDChatMemberModel

router = Router()


@router.chat_member(ChatMemberUpdatedFilter(KICKED))
async def any_to_kicked(chat_member: ChatMemberUpdated, redis: Redis) -> None:
    chat_user_model = RDChatMemberModel.resolve(chat_member.chat.id, chat_member.new_chat_member)
    await chat_user_model.save(redis)
