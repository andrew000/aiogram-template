from __future__ import annotations

import logging
import sys
lazy from typing import TextIO

from utils.log_context import render_log_context
from utils.scrub import scrub

_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d%(ctx)s - %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# Third-party loggers that are too chatty at INFO
_STDLIB_LEVELS: dict[str, int] = {
    "aiogram": logging.INFO,
    "aiohttp": logging.WARNING,
    "asyncio": logging.WARNING,
    "sqlalchemy": logging.WARNING,
}


class _ContextFilter(logging.Filter):
    """Adds `ctx` (the update the record belongs to) for `_FORMAT`."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.ctx = render_log_context()
        return True


class _ScrubFormatter(logging.Formatter):
    """
    Scrubs the whole formatted line, traceback included: an exception message (aiohttp's
    `ClientConnectorError`, ...) may hold the API URL with the bot token or a DSN password.
    """

    def format(self, record: logging.LogRecord) -> str:
        return scrub(super().format(record))


def setup_logging(
    *, stream: TextIO | None = None, level: int = logging.INFO, dev: bool = False
) -> None:
    """
    One handler on the root logger: every library logs through it. Safe to call more than once.

    Lines carry the update context (see `LogContextMiddleware`) and never show
    registered secrets (see `utils.scrub.register_secrets`).
    """
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(_ScrubFormatter(_FORMAT, datefmt=_DATE_FORMAT))
    handler.addFilter(_ContextFilter())

    logging.basicConfig(handlers=[handler], level=level, force=True)
    for name, name_level in _STDLIB_LEVELS.items():
        logging.getLogger(name).setLevel(name_level)
    # SQL queries in development, through the same handler as everything else
    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO if dev else logging.NOTSET)
