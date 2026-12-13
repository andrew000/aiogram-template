from __future__ import annotations

import pytest
from pydantic import ValidationError

from settings import Settings, WebhookConfig

WEBHOOK_URL = "https://example.com/webhook"
WEBHOOK_SECRET = "secret"  # ruff: ignore[hardcoded-password-string]

ENV = {
    "DEVELOPER_ID": "1",
    "BOT_TOKEN": "123456789:AAFakeFakeFakeFakeFakeFakeFakeFake_",
    "PSQL_HOST": "database",
    "PSQL_PORT": "5432",
    "PSQL_USER": "bot",
    "PSQL_PASSWORD": "password",
    "PSQL_DB": "bot",
    "REDIS_HOST": "redis",
    "REDIS_PORT": "6379",
    "REDIS_USER": "default",
    "REDIS_PASSWORD": "password",
    "REDIS_DB": "0",
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    for name in ("WEBHOOKS", "WEBHOOK_URL", "WEBHOOK_SECRET_TOKEN", "DEV"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def webhook_mode(env: pytest.MonkeyPatch) -> None:
    env.setenv("WEBHOOKS", "True")
    env.setenv("WEBHOOK_URL", WEBHOOK_URL)
    env.setenv("WEBHOOK_SECRET_TOKEN", WEBHOOK_SECRET)


def test_polling_needs_no_webhook_settings(env: pytest.MonkeyPatch) -> None:
    env.setenv("WEBHOOK_URL", "")

    assert Settings().webhook is None


def test_webhook_settings_are_ignored_in_polling_mode(env: pytest.MonkeyPatch) -> None:
    env.setenv("WEBHOOK_URL", WEBHOOK_URL)
    env.setenv("WEBHOOK_SECRET_TOKEN", WEBHOOK_SECRET)

    assert Settings().webhook is None


def test_webhook_mode(env: pytest.MonkeyPatch) -> None:
    webhook_mode(env)

    assert Settings().webhook == WebhookConfig(url=WEBHOOK_URL, secret_token=WEBHOOK_SECRET)


@pytest.mark.parametrize("missing", ["WEBHOOK_URL", "WEBHOOK_SECRET_TOKEN"])
def test_webhook_mode_requires_both_values(env: pytest.MonkeyPatch, missing: str) -> None:
    webhook_mode(env)
    env.setenv(missing, "")

    with pytest.raises(ValidationError, match="required with WEBHOOKS=True"):
        Settings()
