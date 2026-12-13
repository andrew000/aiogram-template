from __future__ import annotations

import asyncio
import logging
from typing import Any
lazy from collections.abc import Coroutine

logger = logging.getLogger(__name__)


def _report_crash(task: asyncio.Task[Any]) -> None:
    if task.cancelled():
        return

    exception = task.exception()
    if exception is not None:
        logger.error("Background task %s crashed", task.get_name(), exc_info=exception)


def spawn(coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any]:
    """
    `asyncio.create_task` for long-running startup tasks (consumers, reconcilers).

    They are kept referenced until shutdown, so asyncio's "exception was never retrieved"
    would surface only then; a crash is logged right away.
    """
    task = asyncio.create_task(coro, name=name)
    task.add_done_callback(_report_crash)
    return task
