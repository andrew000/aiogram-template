from __future__ import annotations

import logging

from aiogram.types import (
    BotCommand,
    BotCommandScopeAllChatAdministrators,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    BotCommandScopeDefault,
)
lazy from aiogram import Bot
lazy from aiogram.types import BotCommandScopeUnion
lazy from aiogram_i18n import I18nMiddleware

lazy from stub import I18nContext

logger = logging.getLogger(__name__)


def _commands(i18n: I18nContext) -> list[tuple[BotCommandScopeUnion, list[BotCommand]]]:
    """Command hints per scope, in the locale of `i18n`. Add new commands here."""
    common = [
        BotCommand(command="start", description=i18n.command.start(_path="command_hints.ftl")),
        BotCommand(
            command="language", description=i18n.command.language(_path="command_hints.ftl")
        ),
    ]
    private = [*common]
    group = [*common]
    chat_administrators = [*group]

    return [
        (BotCommandScopeDefault(), private),
        (BotCommandScopeAllPrivateChats(), private),
        (BotCommandScopeAllGroupChats(), group),
        (BotCommandScopeAllChatAdministrators(), chat_administrators),
    ]


async def set_my_commands(bot: Bot, i18n_middleware: I18nMiddleware) -> None:
    """
    Register command hints for every locale, plus the default locale for clients whose
    language has no translation (`language_code` omitted).
    """
    core = i18n_middleware.core
    locales: list[str | None] = [None, *core.available_locales]

    for locale in locales:
        with i18n_middleware.use_context(locale=locale or core.default_locale) as i18n:
            for scope, commands in _commands(i18n):  # type: ignore[arg-type]
                await bot.set_my_commands(commands=commands, scope=scope, language_code=locale)

        logger.info("Set command hints for language %s", locale or "<default>")
