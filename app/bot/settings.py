import urllib.parse
from typing import NamedTuple, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis
from sqlalchemy import URL


class PostgresSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PSQL_")

    host: str
    port: int
    user: str
    password: SecretStr
    db: str


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_")

    host: str
    port: int
    user: str
    password: SecretStr
    db: int


class WebhookConfig(NamedTuple):
    url: str
    secret_token: str


class Settings(BaseSettings):
    model_config = SettingsConfigDict()

    dev: bool = False
    test_server: bool = False
    developer_id: int
    webhooks: bool = False
    bot_token: SecretStr
    # Required only with `WEBHOOKS=True`
    webhook_url: SecretStr | None = None
    webhook_secret_token: SecretStr | None = None

    # Factories, not instances: reading the environment at import would break importing this
    # module without `.env` (unit tests, tools)
    psql: PostgresSettings = Field(default_factory=PostgresSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)

    @field_validator("webhook_url", "webhook_secret_token", mode="before")
    @classmethod
    def _empty_is_missing(cls, value: object) -> object:
        # `WEBHOOK_URL=` in .env is an empty string, not an absent variable
        return None if isinstance(value, str) and not value else value

    @model_validator(mode="after")
    def _webhook_is_configured(self) -> Self:
        if self.webhooks and (self.webhook_url is None or self.webhook_secret_token is None):
            msg = "WEBHOOK_URL and WEBHOOK_SECRET_TOKEN are required with WEBHOOKS=True"
            raise ValueError(msg)
        return self

    @property
    def webhook(self) -> WebhookConfig | None:
        """URL and secret token in webhook mode, `None` in polling mode."""
        if not self.webhooks or self.webhook_url is None or self.webhook_secret_token is None:
            return None
        return WebhookConfig(
            url=self.webhook_url.get_secret_value(),
            secret_token=self.webhook_secret_token.get_secret_value(),
        )

    def psql_dsn(self, is_migration: bool = False) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.psql.user,
            password=self.psql.password.get_secret_value(),
            host=self.psql.host if is_migration or not self.dev else "localhost",
            port=self.psql.port,
            database=self.psql.db,
        )

    async def redis_dsn(self) -> Redis:
        return Redis.from_url(
            "redis://{username}:{password}@{host}:{port}/{db}".format(
                username=self.redis.user,
                password=urllib.parse.quote(self.redis.password.get_secret_value()),
                host=self.redis.host if not self.dev else "localhost",
                port=self.redis.port,
                db=self.redis.db,
            ),
            decode_responses=False,
        )
