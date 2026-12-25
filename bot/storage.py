import asyncpg
import redis.asyncio as aioredis


class Storage:
    def __init__(self, database_url: str, redis_url: str) -> None:
        self.database_url = database_url
        self.redis_url = redis_url
        self.pool: asyncpg.Pool | None = None
        self.redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        self.pool = await asyncpg.create_pool(self.database_url, min_size=1, max_size=5)
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id SERIAL PRIMARY KEY,
                    chat_id BIGINT,
                    kind TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
        self.redis = aioredis.from_url(self.redis_url, decode_responses=True)

    async def close(self) -> None:
        if self.pool:
            await self.pool.close()
        if self.redis:
            await self.redis.aclose()

    async def log_event(self, chat_id: int | None, kind: str, payload: str) -> None:
        if not self.pool:
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO events (chat_id, kind, payload) VALUES ($1, $2, $3)",
                chat_id,
                kind,
                payload[:4000],
            )

    async def get_cached(self, key: str) -> str | None:
        if not self.redis:
            return None
        return await self.redis.get(key)

    async def set_cached(self, key: str, value: str, ttl: int) -> None:
        if not self.redis:
            return
        await self.redis.set(key, value, ex=ttl)
