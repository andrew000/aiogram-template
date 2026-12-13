from __future__ import annotations

import msgspec
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Filter
lazy from aiogram import Bot
lazy from aiogram.types import Chat, TelegramObject, User
lazy from redis.asyncio import Redis

from storages.redis.chat_member import RDChatBotModel, RDChatMemberModel
from utils.telegram_service_ids import ANONYMOUS_ADMIN_USER_ID

ADMINISTRATOR_SET = frozenset({ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR})


class ChatAdminPermission(msgspec.Struct, frozen=True, kw_only=True):
    """Required rights; `None` fields are not checked."""

    can_manage_chat: bool | None = None
    can_delete_messages: bool | None = None
    can_manage_video_chats: bool | None = None
    can_restrict_members: bool | None = None
    can_promote_members: bool | None = None
    can_change_info: bool | None = None
    can_invite_users: bool | None = None
    can_post_messages: bool | None = None
    can_edit_messages: bool | None = None
    can_pin_messages: bool | None = None
    can_manage_topics: bool | None = None


class ChatAdminFilter(Filter):
    """
    Pass chat admins, optionally only those with the given rights. The creator, the bot
    developer and anonymous admins always pass; private chats pass, channels don't.

    The member is read from the Redis cache (kept fresh by the `chat_member` handlers) and
    fetched from Telegram on a miss, which needs the bot to be an admin itself.

    ```python
    @router.message(
        Command("ban"), ChatAdminFilter(ChatAdminPermission(can_restrict_members=True))
    )
    ```
    """

    def __init__(self, permission: ChatAdminPermission | None = None) -> None:
        if permission is not None and not isinstance(permission, ChatAdminPermission):
            msg = "Permission must be ChatAdminPermission or None"
            raise TypeError(msg)

        self.fields = (
            {
                field: value
                for field, value in msgspec.structs.asdict(permission).items()
                if value is not None
            }
            if permission is not None
            else {}
        )

    async def __call__(
        self,
        event: TelegramObject,  # ruff: ignore[unused-method-parameter]
        bot: Bot,
        event_chat: Chat,
        event_from_user: User,
        redis: Redis,
        developer_id: int,
    ) -> bool:
        match event_chat.type:
            case ChatType.PRIVATE:
                return True
            case ChatType.CHANNEL:
                return False

        if event_from_user.id in {developer_id, ANONYMOUS_ADMIN_USER_ID}:
            return True

        chat_member = await RDChatMemberModel.get(
            redis=redis, chat_id=event_chat.id, user_id=event_from_user.id
        )

        if not chat_member:
            bot_member = await RDChatBotModel.get_or_create(
                redis=redis, chat_id=event_chat.id, bot=bot
            )
            if bot_member.status not in ADMINISTRATOR_SET:
                # Bot is not an admin: user's rights can't be checked
                return False

            chat_member = await RDChatMemberModel.resolve(
                chat_id=event_chat.id,
                chat_member=await bot.get_chat_member(
                    chat_id=event_chat.id, user_id=event_from_user.id
                ),
            ).save(redis)

        if chat_member.status == ChatMemberStatus.CREATOR:
            return True

        if chat_member.status != ChatMemberStatus.ADMINISTRATOR:
            return False

        return all(getattr(chat_member, field) == value for field, value in self.fields.items())
