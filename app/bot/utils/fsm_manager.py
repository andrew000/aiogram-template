from __future__ import annotations

from aiogram_i18n.managers.base import BaseManager
lazy from aiogram.types import User
lazy from redis.asyncio import Redis

from storages.redis.user.user_settings_model import UserSettingsRD


class FSMManager(BaseManager):
    key: str

    def __init__(self, key: str = "locale") -> None:
        super().__init__()
        self.key = key

    async def get_locale(
        self,
        event_from_user: User,
        redis: Redis,
        user_settings: UserSettingsRD | None = None,
    ) -> str:
        if user_settings:
            locale: str = user_settings.language_code

        else:
            user_settings = await UserSettingsRD.get(redis, event_from_user.id)

            if user_settings:
                locale: str = user_settings.language_code

            else:
                locale: str = self.default_locale

        return locale

    async def set_locale(self, locale: str) -> None: ...
