from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redis.asyncio import Redis

SCAN_COUNT = 1000


async def delete_by_pattern(redis: Redis, pattern: str) -> int:
    """
    Delete keys matching `pattern` with `SCAN` in batches.

    `KEYS` blocks Redis for the whole keyspace walk, and `DEL` with no keys is an error.
    """
    deleted = 0
    batch: list[bytes | str] = []

    async for key in redis.scan_iter(match=pattern, count=SCAN_COUNT):
        batch.append(key)
        if len(batch) >= SCAN_COUNT:
            deleted += await redis.delete(*batch)
            batch.clear()

    if batch:
        deleted += await redis.delete(*batch)

    return deleted
