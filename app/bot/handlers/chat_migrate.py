from __future__ import annotations

from typing import TYPE_CHECKING, Final, cast

from aiogram import F, Router
from sqlalchemy.exc import IntegrityError

if TYPE_CHECKING:
    from aiogram.types import Message

    from storages.uow import UnitOfWorkFactory

router = Router()

# Supergroup row may be created concurrently by `CheckChatMiddleware` from another update,
# so the PK update conflicts. Next attempt will see and delete that row.
MIGRATE_ATTEMPTS: Final[int] = 2


@router.message(F.migrate_from_chat_id)
async def chat_migrate(msg: Message, uow_factory: UnitOfWorkFactory) -> None:
    # A new `UnitOfWork` per attempt: a rolled back one drops its cache hooks
    for attempt in range(1, MIGRATE_ATTEMPTS + 1):
        try:
            async with uow_factory() as uow:
                await uow.chats.migrate(cast(int, msg.migrate_from_chat_id), msg.chat.id)
        except IntegrityError:
            if attempt == MIGRATE_ATTEMPTS:
                raise
        else:
            break
