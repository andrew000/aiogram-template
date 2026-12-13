from __future__ import annotations

import logging

from aiogram import Router
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramMigrateToChat,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import ErrorEvent  # ruff: ignore[typing-only-third-party-import]
from aiohttp import ClientConnectorError

from errors.errors_classification import (
    BotWasKickedFromChannelError,
    BotWasKickedFromGroupError,
    BotWasKickedFromSuperGroupError,
    ChatRestrictedError,
    NotEnoughRightsToSendTextError,
    QueryTooOldOrInvalidError,
    ReactionInvalidError,
    RequestTimeoutError,
    resolve_exception,
)
from utils.log_context import log_context, update_log_context

router = Router()
logger = logging.getLogger(__name__)


def _log_telegram_error(exception: TelegramAPIError) -> None:
    resolved = resolve_exception(exception)

    match resolved:
        case BotWasKickedFromSuperGroupError() | QueryTooOldOrInvalidError():
            # Silent errors, no need to log
            return

        case ChatRestrictedError():
            logger.info(
                "Chat restricted error: %s. Method: %s", exception.message, exception.method
            )

        case ReactionInvalidError():
            logger.info(
                "Reaction invalid error: %s. Method: %s", exception.message, exception.method
            )

        case NotEnoughRightsToSendTextError():
            logger.info(
                "Not enough rights to send text messages: %s. Method: %s",
                exception.message,
                exception.method,
            )

        case TelegramMigrateToChat():
            logger.info("Migrated to chat. Method: %s", exception.method)

        case BotWasKickedFromGroupError():
            logger.info(
                "Bot was kicked from group error: %s. Method: %s",
                exception.message,
                exception.method,
            )

        case BotWasKickedFromChannelError():
            logger.info(
                "Bot was kicked from channel error: %s. Method: %s",
                exception.message,
                exception.method,
            )

        case RequestTimeoutError():
            logger.info(
                "Request timeout error: %s. Method: %s", exception.message, exception.method
            )

        case TelegramRetryAfter(retry_after=retry_after):
            logger.info(
                "Telegram retry after error: %s. Retry after: %s. Method: %s",
                exception.message,
                retry_after,
                exception.method,
            )

        case TelegramNetworkError():
            logger.info(
                "Telegram network error: %s. Method: %s", exception.message, exception.method
            )

        case _ if resolved is not exception:
            # Classified, but the handler did not catch it: the user most likely got no answer
            logger.info(
                "%s reached errors_handler: %s. Method: %s",
                type(resolved).__name__,
                exception.message,
                exception.method,
            )

        case _:
            # Not classified yet: visible, but not a bug of ours
            logger.warning(
                "Unclassified Telegram API error: %s. Method: %s",
                exception.message,
                exception.method,
                exc_info=exception,
            )


@router.errors()
async def errors_handler(event: ErrorEvent) -> None:
    # `ErrorsMiddleware` runs outside `LogContextMiddleware`, so the context is bound here
    with log_context(update_log_context(event.update)):
        match event.exception:
            case TelegramAPIError():
                _log_telegram_error(event.exception)

            case ClientConnectorError():
                logger.info("Client connector error: %s", event.exception)

            case _:
                logger.error("Unhandled exception: %s", event.exception, exc_info=event.exception)
