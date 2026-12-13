from __future__ import annotations

from http import HTTPStatus
from unittest.mock import Mock
lazy from typing import Any

import pytest
from aiogram.webhook.security import IPFilter
from aiohttp import web

from utils.ip_filter import check_ip, ip_filter_middleware

TELEGRAM_IP = "149.154.167.220"
OTHER_IP = "203.0.113.7"
CADDY_IP = "172.18.0.5"


def make_request(headers: dict[str, str], peer: str = CADDY_IP) -> Mock:
    request = Mock(spec=web.Request)
    request.headers = headers
    request.transport.get_extra_info.return_value = (peer, 12345)
    return request


async def call(request: Mock, handler: Any) -> Any:
    return await ip_filter_middleware(IPFilter.default())(request, handler)


@pytest.mark.parametrize(
    ("headers", "peer", "expected"),
    [
        ({"Cf-Connecting-Ip": TELEGRAM_IP}, CADDY_IP, (TELEGRAM_IP, True)),
        # Cloudflare wins over the proxy header
        (
            {"Cf-Connecting-Ip": OTHER_IP, "X-Forwarded-For": TELEGRAM_IP},
            CADDY_IP,
            (OTHER_IP, False),
        ),
        ({"X-Forwarded-For": f"{TELEGRAM_IP}, {CADDY_IP}"}, CADDY_IP, (TELEGRAM_IP, True)),
        ({}, TELEGRAM_IP, (TELEGRAM_IP, True)),
        ({}, CADDY_IP, (CADDY_IP, False)),
    ],
)
def test_check_ip(headers: dict[str, str], peer: str, expected: tuple[str, bool]) -> None:
    assert check_ip(IPFilter.default(), make_request(headers, peer)) == expected


async def test_blocks_unknown_ip() -> None:
    handler = Mock(side_effect=AssertionError)

    with pytest.raises(web.HTTPUnauthorized):
        await call(make_request({"X-Forwarded-For": OTHER_IP}), handler)


async def test_connection_lost_is_not_an_error(caplog: pytest.LogCaptureFixture) -> None:
    async def handler(_request: web.Request) -> web.StreamResponse:
        msg = "Connection lost"
        raise ConnectionResetError(msg)

    with caplog.at_level("INFO", logger="aiogram.webhook"):
        response = await call(make_request({"X-Forwarded-For": TELEGRAM_IP}), handler)

    assert response.status == HTTPStatus.BAD_REQUEST
    assert [record.levelname for record in caplog.records] == ["INFO"]
