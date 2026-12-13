from __future__ import annotations

lazy from collections.abc import Iterator

import pytest

from utils import scrub as scrub_module
from utils.scrub import register_secrets, scrub, scrub_object

BOT_TOKEN = "123456789:AAFakeFakeFakeFakeFakeFakeFakeFake_"  # ruff: ignore[hardcoded-password-string]
PASSWORD = "p@ss'word"  # ruff: ignore[hardcoded-password-string]


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse]
def no_registered_secrets() -> Iterator[None]:
    saved = (scrub_module._secrets[:], scrub_module._prefixes[:])
    scrub_module._secrets.clear()
    scrub_module._prefixes.clear()
    try:
        yield
    finally:
        scrub_module._secrets[:], scrub_module._prefixes[:] = saved


def test_token_shape_is_scrubbed_without_registration() -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook"

    assert scrub(url) == "https://api.telegram.org/bot<token>/setWebhook"
    assert scrub("chat_id=-1001234567890 user 42:7") == "chat_id=-1001234567890 user 42:7"
    callback_data = "item:382182253:0199c4d2-7b1e-7c3a-9f2e-123456789abc"
    assert scrub(callback_data) == callback_data


def test_registered_secret_is_scrubbed_in_raw_and_url_encoded_form() -> None:
    register_secrets(PASSWORD, "")

    assert (
        scrub(f"redis://default:{PASSWORD}@redis:6379/0") == "redis://default:<secret>@redis:6379/0"
    )
    assert scrub("redis://default:p%40ss%27word@redis") == "redis://default:<secret>@redis"


def test_short_secret_is_not_registered() -> None:
    register_secrets("bot", "admin")

    assert scrub("bot admin panel") == "bot admin panel"


def test_truncated_token_is_scrubbed() -> None:
    cut = f"Request(url='https://api.telegram.org/bot{BOT_TOKEN[:17]}..."
    assert scrub(cut) == "Request(url='https://api.telegram.org/bot<token>..."

    register_secrets(BOT_TOKEN)
    assert scrub(f"token={BOT_TOKEN[:20]}...") == "token=<secret>..."
    assert scrub(f"token={BOT_TOKEN}") == "token=<secret>"
    # FSM storage keys carry the bot id followed by numeric ids: not a token tail
    bot_id = BOT_TOKEN.split(":", maxsplit=1)[0]
    fsm_key = f"fsm:{bot_id}:-1001234567890:42:default:state"
    assert scrub(fsm_key) == fsm_key


def test_scrub_object_walks_nested_values() -> None:
    register_secrets(PASSWORD)
    value = {"a": [{"url": BOT_TOKEN}], "b": (f"x/{PASSWORD}", 1)}

    assert scrub_object(value) == {"a": [{"url": "<token>"}], "b": ("x/<secret>", 1)}
