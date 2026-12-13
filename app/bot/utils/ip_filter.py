from __future__ import annotations

from typing import Any, cast
lazy from asyncio import Transport
lazy from collections.abc import Awaitable, Callable

from aiogram import loggers
from aiohttp import web
from aiohttp.web_middlewares import middleware
lazy from aiogram.webhook.security import IPFilter
lazy from aiohttp.typedefs import Handler


def _left_most(header: str) -> str:
    # Get the left-most ip when there are multiple ips (request went through several proxies)
    ip, *_ = header.split(",", maxsplit=1)
    return ip.strip()


def check_ip(ip_filter: IPFilter, request: web.Request) -> tuple[str, bool]:
    # Cloudflare in front of the reverse proxy
    if cf_connecting_ip := request.headers.get("Cf-Connecting-Ip", ""):
        ip = _left_most(cf_connecting_ip)
        return ip, ip in ip_filter

    # Reverse proxy (Caddy)
    if forwarded_for := request.headers.get("X-Forwarded-For", ""):
        ip = _left_most(forwarded_for)
        return ip, ip in ip_filter

    # When reverse proxy is not configured IP address can be resolved from incoming connection
    if peer_name := cast("Transport", request.transport).get_extra_info("peername"):
        host, _ = peer_name
        return host, host in ip_filter

    # Potentially impossible case
    return "", False  # pragma: no cover


def ip_filter_middleware(ip_filter: IPFilter) -> Callable[[web.Request, Handler], Awaitable[Any]]:
    @middleware
    async def _ip_filter_middleware(request: web.Request, handler: Handler) -> Any:
        ip_address, accept = check_ip(ip_filter=ip_filter, request=request)
        if not accept:
            loggers.webhook.warning("Blocking request from an unauthorized IP: %s", ip_address)
            raise web.HTTPUnauthorized

        try:
            return await handler(request)
        except ConnectionResetError:
            # The proxy dropped the connection before the update body arrived (Telegram gave
            # up on the request). Telegram retries the update; aiohttp would log it as ERROR.
            # The answer goes to a closed connection: aiohttp ignores the failed write.
            loggers.webhook.info("Webhook connection lost before the update was read")
            return web.Response(status=400)

    return _ip_filter_middleware
