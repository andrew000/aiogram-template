from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Final, Self, cast

import msgspec

from storages.psql.user.user_settings_model import Gender
from storages.redis.utils.alchemy_struct import AlchemyStruct
from storages.redis.utils.scan_delete import delete_by_pattern

if TYPE_CHECKING:
    from collections.abc import Iterable

    from redis.asyncio import Redis
    from redis.typing import ExpiryT

ENCODER: Final[msgspec.msgpack.Encoder] = msgspec.msgpack.Encoder()


class UserSettingsRD(
    msgspec.Struct, AlchemyStruct["UserSettingsRD"], kw_only=True, array_like=True
):
    id: int
    language_code: str = msgspec.field(default="en")
    gender: Gender = msgspec.field(default=Gender.m)
    is_banned: bool = msgspec.field(default=False)
    # Keep new optional fields at the end: this struct is encoded as an array in Redis

    @classmethod
    def key(cls, user_id: int | str) -> str:
        return f"{cls.__name__}:{user_id}"

    @classmethod
    async def get(cls, redis: Redis, user_id: int | str) -> Self | None:
        data = await redis.get(cls.key(user_id))
        if data:
            return msgspec.msgpack.decode(cast(bytes, data), type=cls)
        return None

    @classmethod
    async def get_many(cls, redis: Redis, user_ids: Iterable[int]) -> dict[int, Self]:
        unique_user_ids = tuple(dict.fromkeys(user_ids))
        if not unique_user_ids:
            return {}
        values = await redis.mget(*(cls.key(user_id) for user_id in unique_user_ids))
        return {
            user_id: msgspec.msgpack.decode(cast(bytes, value), type=cls)
            for user_id, value in zip(unique_user_ids, values, strict=True)
            if value is not None
        }

    async def save(self, redis: Redis, ttl: ExpiryT = timedelta(days=1)) -> bool:
        return bool(await redis.set(self.key(self.id), ENCODER.encode(self), ex=ttl))

    @classmethod
    async def delete(cls, redis: Redis, user_id: int | str) -> int:
        return await redis.delete(cls.key(user_id))

    @classmethod
    async def delete_all(cls, redis: Redis) -> int:
        return await delete_by_pattern(redis, cls.key("*"))
