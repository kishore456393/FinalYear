from redis.asyncio import Redis
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import create_database_engine


class ReadinessRepository:
    def __init__(self, settings: Settings) -> None:
        self.timeout = settings.readiness_timeout_seconds
        self.engine = create_database_engine(settings)
        self.redis = Redis.from_url(settings.redis_url.get_secret_value())

    async def postgres_ok(self) -> bool:
        async with self.engine.connect() as connection:
            return (await connection.scalar(text("SELECT 1"))) == 1

    async def redis_ok(self) -> bool:
        return bool(await self.redis.ping())

    async def close(self) -> None:
        try:
            await self.redis.aclose()
        finally:
            await self.engine.dispose()
