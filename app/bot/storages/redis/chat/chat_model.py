from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final, Self, cast

import msgspec
from aiogram.enums import ChatType

from storages.redis.utils.alchemy_struct import AlchemyStruct
from storages.redis.utils.scan_delete import delete_by_pattern

if TYPE_CHECKING:
    from redis.asyncio import Redis
    from redis.typing import ExpiryT

ENCODER: Final[msgspec.msgpack.Encoder] = msgspec.msgpack.Encoder()


class ChatRD(msgspec.Struct, AlchemyStruct["ChatRD"], kw_only=True, array_like=True):
    id: int
    chat_type: ChatType
    title: str | None = msgspec.field(default=None)
    username: str | None = msgspec.field(default=None)
    registration_datetime: datetime
    migrate_from_chat_id: int | None = msgspec.field(default=None)
    migrate_datetime: datetime | None = msgspec.field(default=None)
    # Keep new optional fields at the end: this struct is encoded as an array in Redis

    @classmethod
    def key(cls, chat_id: int | str) -> str:
        return f"{cls.__name__}:{chat_id}"

    @classmethod
    async def get(cls, redis: Redis, chat_id: int | str) -> Self | None:
        data = await redis.get(cls.key(chat_id))
        if data:
            return msgspec.msgpack.decode(cast(bytes, data), type=cls)
        return None

    async def save(self, redis: Redis, ttl: ExpiryT = timedelta(days=1)) -> bool:
        return bool(await redis.set(self.key(self.id), ENCODER.encode(self), ex=ttl))

    @classmethod
    async def delete(cls, redis: Redis, chat_id: int | str) -> int:
        return await redis.delete(cls.key(chat_id))

    @classmethod
    async def delete_all(cls, redis: Redis) -> int:
        return await delete_by_pattern(redis, cls.key("*"))
