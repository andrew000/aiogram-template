from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final, cast

from aiogram import BaseMiddleware
from aiogram.types import Chat, Message, TelegramObject, Update, User

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from storages.redis.user import UserRD, UserSettingsRD
    from storages.uow import UnitOfWorkFactory
    from utils.dispatcher_workflow_data import DispatcherWorkflowData

# 777000 is Telegram's user id of service messages
TG_SERVICE_USER_ID: Final[int] = 777000


async def _get_user_model(
    *, uow_factory: UnitOfWorkFactory, user: User, chat: Chat | None
) -> tuple[UserRD, UserSettingsRD]:
    async with uow_factory() as uow:
        return await uow.users.get_or_create(user=user, chat=chat)


def _is_real_user(user: User) -> bool:
    return user.is_bot is False and user.id != TG_SERVICE_USER_ID


class CheckUserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: DispatcherWorkflowData,  # type: ignore[override]
    ) -> Any:
        if TYPE_CHECKING:
            assert isinstance(event, Update)

        match event.event_type:
            case "message":
                user: User = data["event_from_user"]

                if _is_real_user(user):
                    data["user_model"], data["user_settings"] = await _get_user_model(
                        uow_factory=data["uow_factory"], user=user, chat=data["event_chat"]
                    )

                msg: Message = cast(Message, event.event)

                if msg.reply_to_message and msg.reply_to_message.from_user:
                    reply_user = msg.reply_to_message.from_user

                    if _is_real_user(reply_user):
                        (
                            data["reply_user_model"],
                            data["reply_user_settings"],
                        ) = await _get_user_model(
                            uow_factory=data["uow_factory"],
                            user=reply_user,
                            chat=data["event_chat"],
                        )

            case "callback_query" | "my_chat_member" | "chat_member":
                user: User = data["event_from_user"]

                if _is_real_user(user):
                    data["user_model"], data["user_settings"] = await _get_user_model(
                        uow_factory=data["uow_factory"], user=user, chat=data["event_chat"]
                    )

            case "inline_query":
                user: User = data["event_from_user"]

                # Inline queries have no chat
                if _is_real_user(user):
                    data["user_model"], data["user_settings"] = await _get_user_model(
                        uow_factory=data["uow_factory"], user=user, chat=None
                    )

            case _:
                pass

        return await handler(event, cast(dict[str, Any], data))
