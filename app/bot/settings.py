import urllib.parse

from pydantic import SecretStr  # ruff: ignore[typing-only-third-party-import]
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


class Settings(BaseSettings):
    model_config = SettingsConfigDict()

    dev: bool = False
    test_server: bool = False
    developer_id: int
    webhooks: bool = False
    bot_token: SecretStr
    webhook_url: SecretStr
    webhook_secret_token: SecretStr

    psql: PostgresSettings = PostgresSettings()
    redis: RedisSettings = RedisSettings()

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
