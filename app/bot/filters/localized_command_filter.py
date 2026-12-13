from __future__ import annotations

import re
from typing import Any

from aiogram.filters import Filter
lazy from aiogram.types import Message

lazy from stub import I18nContext


def parse_localized_command(text: str, command: str) -> str | None:
    """Arguments after `command` (empty string if none), or `None` if `text` is not it."""
    match = re.fullmatch(
        rf"{re.escape(command)}(?:\s+(.+))?",
        text.strip(),
        flags=re.IGNORECASE | re.DOTALL,
    )
    if match is None:
        return None
    return match.group(1) or ""


class LocalizedCommandFilter(Filter):
    """
    A command written as a word in any locale, with arguments: `ban 1h spam`.

    The FTL value of `key` is the command word; the rest of the text goes to handler's
    `command_args` (or `result_key`).

    ```python
    @router.message(LCF("cmd-ban", _path="cmds/admin.ftl"))
    async def ban(msg: Message, command_args: str) -> None: ...
    ```
    """

    def __init__(self, key: str, *, result_key: str = "command_args", **_: Any) -> None:
        self.key = key
        self.result_key = result_key

    async def __call__(self, message: Message, i18n: I18nContext) -> bool | dict[str, str]:
        if message.text is None:
            return False

        for locale in i18n.core.available_locales:
            command = i18n.core.get(self.key, locale)
            command_args = parse_localized_command(message.text, command)
            if command_args is not None:
                return {self.result_key: command_args}

        return False


LCF: type[LocalizedCommandFilter] = LocalizedCommandFilter
