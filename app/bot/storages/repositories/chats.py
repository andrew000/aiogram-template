from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, TypedDict, Unpack, cast

from aiogram.enums import ChatType
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.sql.operators import eq, ne

from storages.psql.chat import ChatModel, ChatSettingsModel
from storages.redis.chat import ChatRD, ChatSettingsRD

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aiogram.types import Chat
    from redis.asyncio import Redis
    from sqlalchemy.ext.asyncio import AsyncSession

    type AfterCommit = Callable[[Callable[[], Awaitable[object]]], None]


class ChatSettingsUpdate(TypedDict, total=False):
    """Writable `chats_settings` columns; mypy rejects a typo in a field name."""

    language_code: str
    timezone: str | None


class ChatCache:
    """Redis cache of `chats` (`ChatRD`) and `chats_settings` (`ChatSettingsRD`)."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def get_chat(self, chat_id: int) -> ChatRD | None:
        return await ChatRD.get(self.redis, chat_id)

    async def get_settings(self, chat_id: int) -> ChatSettingsRD | None:
        return await ChatSettingsRD.get(self.redis, chat_id)

    async def save_chat(self, chat: ChatRD) -> None:
        await chat.save(self.redis)

    async def save_settings(self, settings: ChatSettingsRD) -> None:
        await settings.save(self.redis)

    async def delete_chat(self, chat_id: int) -> None:
        await ChatRD.delete(self.redis, chat_id)

    async def delete_settings(self, chat_id: int) -> None:
        await ChatSettingsRD.delete(self.redis, chat_id)

    async def delete_all(self) -> None:
        await ChatRD.delete_all(self.redis)
        await ChatSettingsRD.delete_all(self.redis)


class ChatRepository:
    """
    Access to `chats` and `chats_settings`.

    Works inside a session owned by `UnitOfWork` (or borrowed via `from_session`) and never
    commits. Cache changes are deferred to `after_commit`, so a rolled back transaction
    doesn't touch Redis.
    """

    def __init__(
        self,
        *,
        session: AsyncSession,
        cache: ChatCache | None = None,
        after_commit: AfterCommit | None = None,
    ) -> None:
        self.session = session
        self._cache = cache
        self._after_commit = after_commit

    @classmethod
    def from_session(cls, session: AsyncSession) -> ChatRepository:
        """Use a session owned by other code (no `UnitOfWork`): DB access only."""
        return cls(session=session)

    @property
    def cache(self) -> ChatCache:
        if self._cache is None:
            msg = "Cache requires `UnitOfWork`, repository uses a borrowed session"
            raise RuntimeError(msg)
        return self._cache

    def _require_uow(self) -> AfterCommit:
        if self._after_commit is None:
            msg = "Cache changes require `UnitOfWork`, repository uses a borrowed session"
            raise RuntimeError(msg)
        return self._after_commit

    # region Registration

    async def get_or_create(
        self, chat: Chat, *, member_count: int
    ) -> tuple[ChatRD, ChatSettingsRD]:
        """
        Get cached chat, otherwise create/refresh it in DB and cache it after commit.

        `member_count` is fetched by the caller before the transaction: a Telegram call must
        not run while the chat row is locked.
        """
        after_commit = self._require_uow()
        chat_model = await self.cache.get_chat(chat.id)
        chat_settings = await self.cache.get_settings(chat.id)

        if chat_model and chat_settings:
            return chat_model, chat_settings

        db_chat = await self._create_chat(chat, member_count)
        db_settings = await self._create_chat_settings(chat.id)
        await self.session.flush()

        chat_model = ChatRD.from_orm(db_chat)
        chat_settings = ChatSettingsRD.from_orm(db_settings)

        async def save_cache() -> None:
            await self.cache.save_chat(chat_model)
            await self.cache.save_settings(chat_settings)

        after_commit(save_cache)
        return chat_model, chat_settings

    async def _create_chat(self, chat: Chat, member_count: int) -> ChatModel:
        if chat.username:
            # The username moved here from another chat: free it there
            stmt = (
                select(ChatModel)
                .where(eq(ChatModel.username, chat.username), ne(ChatModel.id, chat.id))
                .with_for_update()
            )
            another_chat = await self.session.scalar(stmt)

            if another_chat:
                await self.session.execute(
                    update(ChatModel).where(eq(ChatModel.id, another_chat.id)).values(username=None)
                )

        stmt = select(ChatModel).where(eq(ChatModel.id, chat.id)).with_for_update()
        chat_model = await self.session.scalar(stmt)

        if not chat_model:
            stmt = (
                insert(ChatModel)
                .values(
                    id=chat.id,
                    chat_type=ChatType(chat.type),
                    title=chat.title,
                    username=chat.username,
                    member_count=member_count,
                )
                .on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "chat_type": ChatType(chat.type),
                        "title": chat.title,
                        "username": chat.username,
                        "member_count": member_count,
                    },
                )
                .returning(ChatModel)
            )
            chat_model = await self.session.scalar(stmt)

        else:
            chat_model.title = chat.title
            chat_model.username = chat.username
            chat_model.member_count = member_count

        return cast("ChatModel", chat_model)

    async def _create_chat_settings(self, chat_id: int) -> ChatSettingsModel:
        stmt = (
            insert(ChatSettingsModel)
            .values(id=chat_id)
            .on_conflict_do_update(
                index_elements=["id"], set_={"language_code": ChatSettingsModel.language_code}
            )
            .returning(ChatSettingsModel)
        )
        return cast("ChatSettingsModel", await self.session.scalar(stmt))

    # endregion

    # region Settings

    async def get_settings(self, chat_id: int) -> ChatSettingsRD:
        """Get settings from DB (not from cache)."""
        stmt = select(ChatSettingsModel).where(eq(ChatSettingsModel.id, chat_id))
        settings = await self.session.scalar(stmt)
        if settings is None:
            msg = f"Chat {chat_id} has no settings"
            raise LookupError(msg)
        return ChatSettingsRD.from_orm(settings)

    async def update_settings(
        self, chat_id: int, **fields: Unpack[ChatSettingsUpdate]
    ) -> ChatSettingsRD:
        """Set the given columns; the cache gets the new row after commit."""
        after_commit = self._require_uow()
        # Row lock: the row cached after commit is the committed row, not a snapshot that a
        # concurrent update has already changed
        stmt = select(ChatSettingsModel).where(eq(ChatSettingsModel.id, chat_id)).with_for_update()
        settings = await self.session.scalar(stmt)
        if settings is None:
            msg = f"Chat {chat_id} has no settings"
            raise LookupError(msg)

        for field, value in fields.items():
            setattr(settings, field, value)
        await self.session.flush()

        cached = ChatSettingsRD.from_orm(settings)
        after_commit(lambda: self.cache.save_settings(cached))
        return cached

    # endregion

    # region Chat rows

    async def migrate(self, old_id: int, new_id: int) -> bool:
        """
        Group became a supergroup: move the row to the new id (settings follow through
        `ON UPDATE CASCADE`). A supergroup row registered meanwhile is replaced.
        Both ids leave the cache after commit. False when the group is unknown.
        """
        after_commit = self._require_uow()

        async def drop_cache() -> None:
            for chat_id in (old_id, new_id):
                await self.cache.delete_chat(chat_id)
                await self.cache.delete_settings(chat_id)

        # Also for an unknown group: a supergroup cached by a concurrent update is refreshed
        after_commit(drop_cache)
        group = await self.session.get(ChatModel, old_id, with_for_update=True)
        if group is None:
            return False

        supergroup = await self.session.get(ChatModel, new_id, with_for_update=True)
        if supergroup is not None:
            # `chats_settings.id` has no `ON DELETE CASCADE`: drop the settings row first
            await self.session.execute(
                delete(ChatSettingsModel).where(eq(ChatSettingsModel.id, new_id))
            )
            await self.session.delete(supergroup)
            await self.session.flush()

        group.id = new_id
        group.chat_type = ChatType.SUPERGROUP
        group.migrate_from_chat_id = old_id
        group.migrate_datetime = datetime.now(tz=UTC).replace(tzinfo=None)
        await self.session.flush()
        return True

    # endregion
