from __future__ import annotations

import asyncio
import logging
from http import HTTPStatus

from aiohttp import web
from sqlalchemy import text
lazy from redis.asyncio import Redis
lazy from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

# Loopback only and a port of its own: never published, and outside the webhook app, whose
# IP filter would reject a request from inside the container
HEALTH_HOST = "127.0.0.1"
HEALTH_PORT = 8081
HEALTH_PATH = "/health"
CHECK_TIMEOUT = 3


async def check_health(redis: Redis, db_pool: async_sessionmaker[AsyncSession]) -> dict[str, bool]:
    """`{"postgres": ok, "redis": ok}`: each check gets `CHECK_TIMEOUT` seconds."""

    async def postgres() -> None:
        async with db_pool() as session:
            await session.execute(text("SELECT 1"))

    async def redis_ping() -> None:
        await redis.ping()

    results: dict[str, bool] = {}
    for name, check in (("postgres", postgres), ("redis", redis_ping)):
        try:
            async with asyncio.timeout(CHECK_TIMEOUT):
                await check()
        except Exception as exception:  # ruff: ignore[catch-exception-or-base-exception]
            # Any failure is "unhealthy", not a crash of the health endpoint
            logger.warning("Health check %s failed: %r", name, exception)
            results[name] = False
        else:
            results[name] = True
    return results


async def start_health_server(
    redis: Redis, db_pool: async_sessionmaker[AsyncSession]
) -> web.AppRunner:
    """
    `GET /health` on `127.0.0.1:8081`: 200 if Postgres and Redis answer, 503 otherwise.

    The bot's dependencies are checked, not the polling loop: aiogram retries polling forever
    on network errors and logs every failure.
    """

    async def health(_request: web.Request) -> web.Response:
        results = await check_health(redis, db_pool)
        status = HTTPStatus.OK if all(results.values()) else HTTPStatus.SERVICE_UNAVAILABLE
        return web.json_response(results, status=status)

    app = web.Application()
    app.router.add_get(HEALTH_PATH, health)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, HEALTH_HOST, HEALTH_PORT).start()
    return runner
