from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.logging import logger
from app.core.metrics import analytics_cache_operations
from app.schemas.analytics import AnalyticsResponse

_CACHE_NAMESPACE = "finledger:v1:analytics"


def get_redis_client(request: Request) -> Redis | None:
    return getattr(request.app.state, "redis", None)


RedisClient = Annotated[Redis | None, Depends(get_redis_client)]


class AnalyticsCache:
    @staticmethod
    def _version_key(user_id: UUID) -> str:
        return f"{_CACHE_NAMESPACE}:version:{user_id}"

    @staticmethod
    def _response_key(
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: str,
        date_to: str,
        interval: str,
        version: int,
    ) -> str:
        account_key = str(account_id) if account_id is not None else "all"
        return (
            f"{_CACHE_NAMESPACE}:response:{user_id}:{account_key}:"
            f"{date_from}:{date_to}:{interval}:g{version}"
        )

    @staticmethod
    async def _version(redis: Redis, user_id: UUID) -> int | None:
        try:
            value = await redis.get(AnalyticsCache._version_key(user_id))
        except (RedisError, TimeoutError) as exc:
            await logger.awarning(
                "analytics_cache_version_failed",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            return None

        if value is None:
            return 0
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            await logger.aerror(
                "analytics_cache_version_invalid",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            return None

    @staticmethod
    async def get(
        redis: Redis | None,
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: str,
        date_to: str,
        interval: str,
    ) -> AnalyticsResponse | None:
        if redis is None:
            analytics_cache_operations.labels(
                operation="get",
                result="disabled",
            ).inc()
            return None

        version = await AnalyticsCache._version(redis, user_id)
        if version is None:
            analytics_cache_operations.labels(
                operation="get",
                result="failure",
            ).inc()
            return None

        key = AnalyticsCache._response_key(
            user_id=user_id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            interval=interval,
            version=version,
        )
        try:
            value = await redis.get(key)
        except (RedisError, TimeoutError) as exc:
            await logger.awarning(
                "analytics_cache_read_failed",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            analytics_cache_operations.labels(
                operation="get",
                result="failure",
            ).inc()
            return None

        if value is None:
            analytics_cache_operations.labels(
                operation="get",
                result="miss",
            ).inc()
            return None

        try:
            response = AnalyticsResponse.model_validate_json(value)
            analytics_cache_operations.labels(
                operation="get",
                result="hit",
            ).inc()
            return response
        except (ValidationError, ValueError) as exc:
            await logger.aerror(
                "analytics_cache_payload_invalid",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            try:
                await redis.delete(key)
            except (RedisError, TimeoutError) as delete_error:
                await logger.awarning(
                    "analytics_cache_invalid_payload_delete_failed",
                    user_id=str(user_id),
                    error=type(delete_error).__name__,
                )
            analytics_cache_operations.labels(
                operation="get",
                result="failure",
            ).inc()
            return None

    @staticmethod
    async def set(
        redis: Redis | None,
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: str,
        date_to: str,
        interval: str,
        response: AnalyticsResponse,
    ) -> None:
        if redis is None:
            analytics_cache_operations.labels(
                operation="set",
                result="disabled",
            ).inc()
            return

        version = await AnalyticsCache._version(redis, user_id)
        if version is None:
            analytics_cache_operations.labels(
                operation="set",
                result="failure",
            ).inc()
            return

        key = AnalyticsCache._response_key(
            user_id=user_id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            interval=interval,
            version=version,
        )
        try:
            await redis.set(
                key,
                response.model_dump_json(),
                ex=get_settings().ANALYTICS_CACHE_TTL_SECONDS,
            )
            analytics_cache_operations.labels(
                operation="set",
                result="success",
            ).inc()
        except (RedisError, TimeoutError) as exc:
            await logger.awarning(
                "analytics_cache_write_failed",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            analytics_cache_operations.labels(
                operation="set",
                result="failure",
            ).inc()

    @staticmethod
    async def invalidate_user(redis: Redis | None, user_id: UUID) -> None:
        if redis is None:
            analytics_cache_operations.labels(
                operation="invalidate",
                result="disabled",
            ).inc()
            return
        try:
            await redis.incr(AnalyticsCache._version_key(user_id))
            analytics_cache_operations.labels(
                operation="invalidate",
                result="success",
            ).inc()
        except (RedisError, TimeoutError) as exc:
            await logger.awarning(
                "analytics_cache_invalidation_failed",
                user_id=str(user_id),
                error=type(exc).__name__,
            )
            analytics_cache_operations.labels(
                operation="invalidate",
                result="failure",
            ).inc()
