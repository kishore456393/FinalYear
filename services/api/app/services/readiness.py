import asyncio
from collections.abc import Awaitable

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app.repositories.readiness import ReadinessRepository


async def check_dependency(check: Awaitable[bool], timeout: float) -> bool:
    try:
        async with asyncio.timeout(timeout):
            return await check
    except (TimeoutError, OSError, RedisError, SQLAlchemyError):
        return False


async def is_ready(repository: ReadinessRepository) -> bool:
    results = await asyncio.gather(
        check_dependency(repository.postgres_ok(), repository.timeout),
        check_dependency(repository.redis_ok(), repository.timeout),
    )
    return all(results)
