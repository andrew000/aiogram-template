from __future__ import annotations

import asyncio
import logging
from io import StringIO
lazy from collections.abc import Iterator

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage
from aiogram.types import Chat, ErrorEvent, Message, Update, User

from errors.aiogram_errors import errors_handler
from middlewares.log_context_middleware import LogContextMiddleware
from utils import scrub as scrub_module
from utils.background import spawn
from utils.log_context import update_log_context
from utils.log_setup import _STDLIB_LEVELS, setup_logging
from utils.scrub import register_secrets

BOT_TOKEN = "123456789:AAFakeFakeFakeFakeFakeFakeFakeFake_"  # ruff: ignore[hardcoded-password-string]
CONTEXT = "[update_id=7 event_type=message user_id=42 chat_id=-100]"

logger = logging.getLogger("tests.logging")


@pytest.fixture
def log_output() -> Iterator[StringIO]:
    root = logging.getLogger()
    saved_root = (root.handlers[:], root.level)
    saved_levels = {name: logging.getLogger(name).level for name in _STDLIB_LEVELS}
    saved_secrets = (scrub_module._secrets[:], scrub_module._prefixes[:])

    stream = StringIO()
    setup_logging(stream=stream)
    try:
        yield stream
    finally:
        root.handlers[:], root.level = saved_root
        for name, level in saved_levels.items():
            logging.getLogger(name).setLevel(level)
        scrub_module._secrets[:], scrub_module._prefixes[:] = saved_secrets


def _message_update() -> Update:
    message = Message(
        message_id=1,
        date=0,  # type: ignore[arg-type]
        chat=Chat(id=-100, type="supergroup"),
        from_user=User(id=42, is_bot=False, first_name="A"),
        text="hi",
    )
    return Update(update_id=7, message=message)


def test_update_log_context_tolerates_update_without_event() -> None:
    assert update_log_context(Update(update_id=1)) == {
        "update_id": 1,
        "event_type": "unknown",
        "user_id": None,
        "chat_id": None,
    }


def test_setup_logging_is_idempotent() -> None:
    root = logging.getLogger()
    saved = (root.handlers[:], root.level)
    try:
        setup_logging(stream=StringIO())
        setup_logging(stream=StringIO())
        assert len(root.handlers) == 1
    finally:
        root.handlers[:], root.level = saved


def test_records_outside_update_have_no_context(log_output: StringIO) -> None:
    logger.info("plain")

    line = log_output.getvalue().rstrip()
    assert "INFO     | tests.logging:test_records_outside_update_have_no_context:" in line
    assert line.endswith(" - plain")
    assert "[" not in line


def test_secrets_are_scrubbed_in_tracebacks(log_output: StringIO) -> None:
    register_secrets(BOT_TOKEN)

    def request() -> None:
        # Like aiohttp: the URL with the token is in the exception message
        msg = f"request to https://api.telegram.org/bot{BOT_TOKEN}/getMe failed"
        raise RuntimeError(msg)

    try:
        request()
    except RuntimeError:
        logger.exception("boom")

    output = log_output.getvalue()
    assert "Traceback" in output
    assert BOT_TOKEN not in output
    assert "bot<secret>/getMe" in output


async def test_middleware_adds_context_to_handler_and_task_logs(log_output: StringIO) -> None:
    async def task() -> None:
        await asyncio.sleep(0)
        logger.info("task")

    async def handler(_event: object, _data: dict[str, object]) -> None:
        logger.info("inside")
        # Background tasks copy the context of the update that spawned them
        await spawn(task(), name="t")

    await LogContextMiddleware()(handler, _message_update(), {})
    logger.info("after")

    lines = log_output.getvalue().splitlines()
    assert f"{CONTEXT} - inside" in lines[0]
    assert f"{CONTEXT} - task" in lines[1]
    assert "[" not in lines[2]


async def test_errors_handler_logs_with_context(log_output: StringIO) -> None:
    event = ErrorEvent(update=_message_update(), exception=RuntimeError("boom"))

    await errors_handler(event)

    output = log_output.getvalue()
    assert "ERROR    | errors.aiogram_errors:errors_handler" in output
    assert f"{CONTEXT} - Unhandled exception: boom" in output


async def test_errors_handler_warns_about_unclassified_telegram_error(
    log_output: StringIO,
) -> None:
    error = TelegramBadRequest(method=SendMessage(chat_id=1, text="x"), message="Bad Request: new")

    await errors_handler(ErrorEvent(update=_message_update(), exception=error))

    assert "WARNING" in log_output.getvalue()
    assert "Unclassified Telegram API error" in log_output.getvalue()
