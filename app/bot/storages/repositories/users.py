from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast

from aiogram.enums import ChatType
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.sql.operators import eq, ne

from storages.psql.user import UserModel, UserSettingsModel
from storages.redis.user import UserRD, UserSettingsRD

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterable

    from aiogram.types import Chat, User
    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import AsyncSession

    type AfterCommit = Callable[[Callable[[], Awaitable[object]]], None]


class UserCache:
    """Redis cache of `users` (`UserRD`) and `users_settings` (`UserSettingsRD`)."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def get_user(self, user_id: int) -> UserRD | None:
        return await UserRD.get(self.redis, user_id)

    async def get_settings(self, user_id: int) -> UserSettingsRD | None:
        return await UserSettingsRD.get(self.redis, user_id)

    async def get_users(self, user_ids: Iterable[int]) -> dict[int, UserRD]:
        return await UserRD.get_many(self.redis, user_ids)

    async def get_settings_many(self, user_ids: Iterable[int]) -> dict[int, UserSettingsRD]:
        return await UserSettingsRD.get_many(self.redis, user_ids)

    async def save_user(self, user: UserRD) -> None:
        await user.save(self.redis)

    async def save_settings(self, settings: UserSettingsRD) -> None:
        await settings.save(self.redis)

    async def delete_user(self, user_id: int) -> None:
        await UserRD.delete(self.redis, user_id)

    async def delete_settings(self, user_id: int) -> None:
        await UserSettingsRD.delete(self.redis, user_id)

    async def delete_all(self) -> None:
        await UserRD.delete_all(self.redis)
        await UserSettingsRD.delete_all(self.redis)


class UserRepository:
    """
    Access to `users` and `users_settings`.

    Works inside a session owned by `UnitOfWork` (or borrowed via `from_session`) and never
    commits. Cache changes are deferred to `after_commit`, so a rolled back transaction
    doesn't touch Redis.
    """

    def __init__(
        self,
        *,
        session: AsyncSession,
        cache: UserCache | None = None,
        after_commit: AfterCommit | None = None,
    ) -> None:
        self.session = session
        self._cache = cache
        self._after_commit = after_commit

    @classmethod
    def from_session(cls, session: AsyncSession) -> UserRepository:
        """
        Use a session owned by other code (no `UnitOfWork`).

        Only DB access is available: methods that use cache or change it are refused.
        """
        return cls(session=session)

    @property
    def cache(self) -> UserCache:
        if self._cache is None:
            msg = "Cache requires `UnitOfWork`, repository uses a borrowed session"
            raise RuntimeError(msg)
        return self._cache

    def _require_uow(self) -> AfterCommit:
        """Refuse cache changes on a borrowed session before any DB work is done."""
        if self._after_commit is None:
            msg = "Cache changes require `UnitOfWork`, repository uses a borrowed session"
            raise RuntimeError(msg)
        return self._after_commit

    # region Registration

    async def get_or_create(self, user: User, chat: Chat | None) -> tuple[UserRD, UserSettingsRD]:
        """Get cached user, otherwise create/refresh it in DB and cache it after commit."""
        after_commit = self._require_uow()
        user_model = await self.cache.get_user(user.id)
        user_settings = await self.cache.get_settings(user.id)

        if user_model and user_settings:
            return user_model, user_settings

        db_user = await self._create_user(user=user, chat=chat)
        db_settings = await self._create_user_settings(user.id)

        user_model = UserRD.from_orm(db_user)
        user_settings = UserSettingsRD.from_orm(db_settings)

        async def save_cache() -> None:
            await self.cache.save_user(user_model)
            await self.cache.save_settings(user_settings)

        after_commit(save_cache)
        return user_model, user_settings

    async def _create_user(self, user: User, chat: Chat | None) -> UserModel:
        if user.username:
            # The username moved here from another user: free it there
            stmt = (
                select(UserModel)
                .where(eq(UserModel.username, user.username), ne(UserModel.id, user.id))
                .with_for_update()
            )
            another_user: UserModel | None = await self.session.scalar(stmt)

            if another_user:
                await self.session.execute(
                    update(UserModel).where(eq(UserModel.id, another_user.id)).values(username=None)
                )

        stmt = select(UserModel).where(eq(UserModel.id, user.id)).with_for_update()
        user_model: UserModel | None = await self.session.scalar(stmt)
        now = datetime.now(tz=UTC).replace(tzinfo=None)

        if not user_model:
            stmt = (
                insert(UserModel)
                .values(
                    id=user.id,
                    username=user.username,
                    first_name=user.first_name,
                    last_name=user.last_name,
                    pm_active=chat.type == ChatType.PRIVATE if chat else False,
                )
                .on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "username": user.username,
                        "first_name": user.first_name,
                        "last_name": user.last_name,
                        "last_active": now,
                    },
                )
                .returning(UserModel)
            )
            user_model = await self.session.scalar(stmt)

        else:
            user_model.username = user.username
            user_model.first_name = user.first_name
            user_model.last_name = user.last_name
            user_model.last_active = now

        return cast("UserModel", user_model)

    async def _create_user_settings(self, user_id: int) -> UserSettingsModel:
        stmt = (
            insert(UserSettingsModel)
            .values(id=user_id)
            .on_conflict_do_update(
                index_elements=["id"], set_={"language_code": UserSettingsModel.language_code}
            )
            .returning(UserSettingsModel)
        )
        return cast("UserSettingsModel", await self.session.scalar(stmt))

    # endregion

    # region Settings

    async def get_settings(
        self, user_id: int, *, for_update: bool = False
    ) -> UserSettingsRD | None:
        """Get settings from DB (not from cache)."""
        stmt = select(UserSettingsModel).where(eq(UserSettingsModel.id, user_id))
        if for_update:
            stmt = stmt.with_for_update()
        settings: UserSettingsModel | None = await self.session.scalar(stmt)
        return UserSettingsRD.from_orm(settings) if settings is not None else None

    async def set_language(self, user_id: int, language_code: str) -> None:
        after_commit = self._require_uow()
        await self._update_settings(user_id, language_code=language_code)
        after_commit(lambda: self.cache.delete_settings(user_id))

    async def set_banned(self, user_id: int, *, is_banned: bool) -> bool:
        """Set ban status. Return `False` if user has no settings."""
        after_commit = self._require_uow()
        if await self.get_settings(user_id, for_update=True) is None:
            return False
        await self._update_settings(user_id, is_banned=is_banned)
        after_commit(lambda: self.cache.delete_settings(user_id))
        return True

    async def _update_settings(self, user_id: int, **values: object) -> None:
        stmt = update(UserSettingsModel).where(eq(UserSettingsModel.id, user_id)).values(**values)
        await self.session.execute(stmt)

    # endregion

    # region Users

    async def set_pm_active(self, user_id: int, *, is_active: bool) -> UserRD | None:
        """
        Bot was (un)blocked in private chat. Cached user is replaced after commit.

        Return `None` if user is unknown (its cache is dropped after commit).
        """
        after_commit = self._require_uow()
        stmt = (
            update(UserModel)
            .where(eq(UserModel.id, user_id))
            .values(pm_active=is_active)
            .returning(UserModel)
        )
        db_user: UserModel | None = await self.session.scalar(stmt)
        if db_user is None:
            after_commit(lambda: self.cache.delete_user(user_id))
            return None
        user_model = UserRD.from_orm(db_user)
        after_commit(lambda: self.cache.save_user(user_model))
        return user_model

    # endregion
