from __future__ import annotations

from contextlib import asynccontextmanager
from http import HTTPStatus
from unittest.mock import AsyncMock, MagicMock
lazy from collections.abc import AsyncGenerator

import aiohttp
import pytest

from utils.health import HEALTH_HOST, HEALTH_PATH, HEALTH_PORT, start_health_server


def make_db_pool(*, fails: bool = False) -> MagicMock:
    session = MagicMock()
    session.execute = AsyncMock(side_effect=OSError("connection refused") if fails else None)

    @asynccontextmanager
    async def open_session() -> AsyncGenerator[MagicMock]:
        yield session

    return MagicMock(side_effect=open_session)


def make_redis(*, fails: bool = False) -> MagicMock:
    redis = MagicMock()
    redis.ping = AsyncMock(side_effect=ConnectionError("refused") if fails else None)
    return redis


async def get_health(redis: MagicMock, db_pool: MagicMock) -> tuple[int, dict[str, bool]]:
    runner = await start_health_server(redis=redis, db_pool=db_pool)
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(f"http://{HEALTH_HOST}:{HEALTH_PORT}{HEALTH_PATH}") as response,
        ):
            return response.status, await response.json()
    finally:
        await runner.cleanup()


async def test_healthy() -> None:
    status, body = await get_health(make_redis(), make_db_pool())

    assert status == HTTPStatus.OK
    assert body == {"postgres": True, "redis": True}


@pytest.mark.parametrize(
    ("redis_fails", "postgres_fails"),
    [(True, False), (False, True)],
)
async def test_unhealthy_dependency(redis_fails: bool, postgres_fails: bool) -> None:
    status, body = await get_health(
        make_redis(fails=redis_fails), make_db_pool(fails=postgres_fails)
    )

    assert status == HTTPStatus.SERVICE_UNAVAILABLE
    assert body == {"postgres": not postgres_fails, "redis": not redis_fails}
