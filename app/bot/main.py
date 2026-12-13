from __future__ import annotations

import asyncio
import logging
from functools import partial
from pathlib import Path
from typing import cast

import msgspec
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import PRODUCTION, TEST
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiogram.webhook.security import DEFAULT_TELEGRAM_NETWORKS, IPFilter
from aiogram_i18n import I18nMiddleware
from aiogram_i18n.cores import FluentRuntimeCore
from aiohttp import web
from aiohttp.typedefs import Middleware
lazy from redis.asyncio import Redis

import errors
import handlers
from middlewares.check_ban_middleware import CheckBanMiddleware
from middlewares.check_chat_middleware import CheckChatMiddleware
from middlewares.check_user_middleware import CheckUserMiddleware
from middlewares.inaccessible_message_middleware import InaccessibleMessageMiddleware
from middlewares.log_context_middleware import LogContextMiddleware
from middlewares.plain_answer_middleware import PlainAnswerMiddleware
from middlewares.throttling_middleware import ThrottlingMiddleware
from settings import Settings
from storages.psql.base import close_db_pool, create_db_pool
from storages.uow import UnitOfWorkFactory
from utils.command_hints import set_my_commands
from utils.dispatcher_workflow_data import DispatcherWorkflowData
from utils.fsm_manager import FSMManager
from utils.health import start_health_server
from utils.ip_filter import ip_filter_middleware
from utils.log_setup import setup_logging
from utils.scrub import register_secrets

logger = logging.getLogger(__name__)


async def startup(dispatcher: Dispatcher, bot: Bot, settings: Settings, redis: Redis) -> None:
    await bot.delete_webhook(drop_pending_updates=True)

    if (webhook := settings.webhook) is not None:
        await bot.set_webhook(
            url=webhook.url,
            allowed_updates=dispatcher.resolve_used_update_types(),
            secret_token=webhook.secret_token,
        )

    workflow_data = cast(DispatcherWorkflowData, dispatcher.workflow_data)

    engine, db_pool = create_db_pool(settings)
    workflow_data["db_pool"] = db_pool
    workflow_data["db_pool_closer"] = partial(close_db_pool, engine)
    workflow_data["uow_factory"] = UnitOfWorkFactory(db_pool=db_pool, redis=redis)

    dispatcher.message.middleware(ThrottlingMiddleware(redis))
    dispatcher.callback_query.middleware(ThrottlingMiddleware(redis))

    dispatcher.message.middleware(CheckBanMiddleware())
    dispatcher.callback_query.middleware(CheckBanMiddleware())

    # First outer middleware: lines of the check middlewares carry the update context too
    dispatcher.update.outer_middleware(LogContextMiddleware())
    dispatcher.update.outer_middleware(CheckChatMiddleware())
    dispatcher.update.outer_middleware(CheckUserMiddleware())
    # Outer: filters run before inner middlewares. Runs after the update-level i18n middleware
    dispatcher.callback_query.outer_middleware(InaccessibleMessageMiddleware())

    i18n_middleware = I18nMiddleware(
        core=FluentRuntimeCore(path=Path(__file__).parent / "locales" / "{locale}"),
        manager=FSMManager(),
    )
    i18n_middleware.setup(dispatcher=dispatcher)
    await i18n_middleware.core.startup()

    await set_my_commands(bot=bot, i18n_middleware=i18n_middleware)

    # Last: the container turns healthy only once startup is done
    workflow_data["health_runner"] = await start_health_server(redis=redis, db_pool=db_pool)

    logger.info("Bot started")


async def shutdown(dispatcher: Dispatcher) -> None:
    workflow_data = cast(DispatcherWorkflowData, dispatcher.workflow_data)
    await workflow_data["health_runner"].cleanup()
    await workflow_data["db_pool_closer"]()
    logger.info("Bot stopped")


async def main() -> None:
    settings = Settings()
    setup_logging(dev=settings.dev)
    # Exception messages may hold the API URL with the token, or a DSN with a password
    webhook = settings.webhook
    register_secrets(
        settings.bot_token.get_secret_value(),
        settings.psql.password.get_secret_value(),
        settings.redis.password.get_secret_value(),
        *([webhook.secret_token] if webhook is not None else []),
    )

    # TelegramLocalBotAPIServer
    # api = TelegramAPIServer.from_base("http://telegram-bot-api:8081")
    # api = TelegramAPIServer.from_base("http://localhost:8081")
    api = TEST if settings.test_server is True else PRODUCTION

    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        session=AiohttpSession(api=api),
        default=DefaultBotProperties(parse_mode="HTML"),
    )
    bot.session.middleware(PlainAnswerMiddleware())

    storage = RedisStorage(
        redis=await settings.redis_dsn(),
        key_builder=DefaultKeyBuilder(with_bot_id=True, with_destiny=True),
        json_loads=msgspec.json.decode,
        json_dumps=partial(lambda obj: str(msgspec.json.encode(obj), encoding="utf-8")),
    )

    dp = Dispatcher(
        storage=storage,
        events_isolation=SimpleEventIsolation(),
        settings=settings,
        redis=storage.redis,
        developer_id=settings.developer_id,
    )
    dp.include_routers(handlers.router, errors.router)
    dp.startup.register(startup)
    dp.shutdown.register(shutdown)

    if webhook is not None:
        app = web.Application(
            middlewares=[
                cast(Middleware, ip_filter_middleware(IPFilter(DEFAULT_TELEGRAM_NETWORKS)))
            ],
        )

        SimpleRequestHandler(
            dispatcher=dp,
            bot=bot,
            secret_token=webhook.secret_token,
        ).register(app, "/webhook")
        setup_application(app, dp, bot=bot)

        await web._run_app(app, host="0.0.0.0", port=8080)

    else:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    # Aiogram automatically sets the event loop policy to uvloop if available.
    # I really don't like it, because it should be set by the developer.
    # Developer decides which event loop to use.
    asyncio.run(main())
