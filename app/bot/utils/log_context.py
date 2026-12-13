from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypedDict
lazy from collections.abc import Generator

from aiogram.dispatcher.middlewares.user_context import UserContextMiddleware
from aiogram.types.update import UpdateTypeLookupError
lazy from aiogram.types import Update


class UpdateLogContext(TypedDict):
    update_id: int
    event_type: str
    user_id: int | None
    chat_id: int | None


# Context keys in the order they are printed
CONTEXT_KEYS: tuple[str, ...] = ("update_id", "event_type", "user_id", "chat_id")

# A context var, not a logger adapter: background tasks (`spawn`) copy it, so their lines
# still point to the update that started them
_current: ContextVar[UpdateLogContext | None] = ContextVar("update_log_context", default=None)


def update_log_context(update: Update) -> UpdateLogContext:
    """Fields that identify an update in log lines."""
    event_context = UserContextMiddleware.resolve_event_context(update)

    try:
        event_type = update.event_type
    except UpdateTypeLookupError:
        event_type = "unknown"

    return UpdateLogContext(
        update_id=update.update_id,
        event_type=event_type,
        user_id=event_context.user_id,
        chat_id=event_context.chat_id,
    )


@contextmanager
def log_context(context: UpdateLogContext) -> Generator[None]:
    """Every log record made inside the block carries `context`."""
    token = _current.set(context)
    try:
        yield
    finally:
        _current.reset(token)


def render_log_context() -> str:
    """` [update_id=1 event_type=message user_id=2]`; empty outside an update."""
    context = _current.get()
    if context is None:
        return ""

    parts = [f"{key}={context[key]}" for key in CONTEXT_KEYS if context.get(key) is not None]  # type: ignore[literal-required]
    return f" [{' '.join(parts)}]"
