from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

# Telegram bot token: `<bot id>:<exactly 35 chars>`; catches tokens nobody registered (other
# bots). Exact length keeps `<user_id>:<uuid>` in callback data untouched.
_TOKEN_SHAPE = re.compile(r"(?<!\d)\d{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])")
# Token inside an API URL, however much of it is left: `diagnose` and Sentry truncate long
# reprs, and a cut `.../bot123456789:Ab3_xAb...` matches neither the secret nor the shape
_TOKEN_IN_URL = re.compile(r"bot\d{8,10}:[A-Za-z0-9_-]{1,35}")
_TOKEN_CHARS = r"[A-Za-z0-9_-]{1,35}"  # ruff: ignore[hardcoded-password-string]

# A shorter value in logs is more likely a word than a secret; it would mangle every line
MIN_SECRET_LENGTH = 8

_secrets: list[str] = []
_prefixes: list[re.Pattern[str]] = []


def register_secrets(*values: str) -> None:
    """
    Exact values to hide in logs and Sentry events: bot token, passwords, ...

    The URL-encoded form is registered too (passwords inside DSNs). For a bot token, its
    `<bot id>:` followed by any part of the secret is matched as well (truncated reprs).
    """
    for value in values:
        if len(value) < MIN_SECRET_LENGTH:
            continue
        for form in (value, quote(value, safe="")):
            if form not in _secrets:
                _secrets.append(form)
        if _TOKEN_SHAPE.fullmatch(value):
            bot_id = value.split(":", 1)[0]
            # A letter must follow: `<bot id>:<chat id>:...` in FSM storage keys stays readable
            _prefixes.append(
                re.compile(rf"(?<!\d){bot_id}:(?=[A-Za-z0-9_-]*[A-Za-z_]){_TOKEN_CHARS}")
            )


def scrub(text: str) -> str:
    """Replace registered secrets and anything shaped like a bot token."""
    for secret in _secrets:
        text = text.replace(secret, "<secret>")
    for prefix in _prefixes:
        text = prefix.sub("<secret>", text)
    text = _TOKEN_SHAPE.sub("<token>", text)
    return _TOKEN_IN_URL.sub("bot<token>", text)


def scrub_object(value: Any) -> Any:
    """`scrub` for every string inside nested dicts/lists/tuples (a Sentry event). Keys stay."""
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, dict):
        return {key: scrub_object(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub_object(item) for item in value]
    if isinstance(value, tuple):
        return tuple(scrub_object(item) for item in value)
    return value
