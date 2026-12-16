from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from app.core.cache import AnalyticsCache
from app.schemas.analytics import (
    AnalyticsChanges,
    AnalyticsResponse,
    AnalyticsSummary,
    AnalyticsTotals,
)


class FakeRedis:
    def __init__(self, *, unavailable: bool = False):
        self.values: dict[str, str] = {}
        self.expirations: dict[str, float] = {}
        self.clock = 0.0
        self.unavailable = unavailable
        self.last_ttl: int | None = None

    def _ensure_available(self) -> None:
        if self.unavailable:
            raise RedisError("Redis unavailable")

    async def get(self, key: str) -> str | None:
        self._ensure_available()
        if self.expirations.get(key, float("inf")) <= self.clock:
            self.values.pop(key, None)
            self.expirations.pop(key, None)
            return None
        return self.values.get(key)

    async def set(self, key: str, value: str, *, ex: int) -> None:
        self._ensure_available()
        self.values[key] = value
        self.last_ttl = ex
        self.expirations[key] = self.clock + ex

    async def incr(self, key: str) -> int:
        self._ensure_available()
        value = int(self.values.get(key, "0")) + 1
        self.values[key] = str(value)
        return value

    async def delete(self, key: str) -> int:
        self._ensure_available()
        self.expirations.pop(key, None)
        return int(self.values.pop(key, None) is not None)


def create_response() -> AnalyticsResponse:
    current = AnalyticsTotals(
        currency="INR",
        transaction_count=1,
        money_in=Decimal("123456789012.34"),
        money_out=Decimal("0.00"),
        net_movement=Decimal("123456789012.34"),
        transfer_volume=Decimal("0.00"),
        transfer_in=None,
        transfer_out=None,
    )
    previous = AnalyticsTotals(
        currency="INR",
        transaction_count=0,
        money_in=Decimal("0.00"),
        money_out=Decimal("0.00"),
        net_movement=Decimal("0.00"),
        transfer_volume=Decimal("0.00"),
        transfer_in=None,
        transfer_out=None,
    )
    return AnalyticsResponse(
        date_from=date(2025, 1, 1),
        date_to=date(2025, 1, 30),
        previous_date_from=date(2024, 12, 2),
        previous_date_to=date(2024, 12, 31),
        timezone="Asia/Kolkata",
        interval="week",
        account_id=None,
        summary=[
            AnalyticsSummary(
                currency="INR",
                current=current,
                previous=previous,
                change=AnalyticsChanges(
                    money_in=Decimal("123456789012.34"),
                    money_in_percent=None,
                    money_out=Decimal("0.00"),
                    money_out_percent=None,
                    net_movement=Decimal("123456789012.34"),
                    net_movement_percent=None,
                    transfer_volume=Decimal("0.00"),
                    transfer_volume_percent=None,
                ),
            )
        ],
        trends=[],
        type_distribution=[],
        largest_transactions=[],
    )


async def cache_response(
    redis: FakeRedis,
    user_id,
    response: AnalyticsResponse,
) -> None:
    await AnalyticsCache.set(
        redis,
        user_id=user_id,
        account_id=None,
        date_from="2025-01-01",
        date_to="2025-01-30",
        interval="week",
        response=response,
    )


async def get_cached_response(redis: FakeRedis, user_id) -> AnalyticsResponse | None:
    return await AnalyticsCache.get(
        redis,
        user_id=user_id,
        account_id=None,
        date_from="2025-01-01",
        date_to="2025-01-30",
        interval="week",
    )


@pytest.mark.asyncio
async def test_cache_round_trip_preserves_user_scope_and_ttl():
    redis = FakeRedis()
    user_id = uuid4()
    response = create_response()

    await cache_response(redis, user_id, response)

    cached = await get_cached_response(redis, user_id)
    assert redis.last_ttl is not None and redis.last_ttl > 0
    assert cached is not None
    assert cached == response
    assert cached.summary[0].current.money_in == Decimal("123456789012.34")
    assert await get_cached_response(redis, uuid4()) is None


@pytest.mark.asyncio
async def test_user_version_invalidation_makes_cached_responses_unreachable():
    redis = FakeRedis()
    user_id = uuid4()
    response = create_response()
    await cache_response(redis, user_id, response)

    await AnalyticsCache.invalidate_user(redis, user_id)

    assert await get_cached_response(redis, user_id) is None
    await cache_response(redis, user_id, response)
    assert await get_cached_response(redis, user_id) == response


@pytest.mark.asyncio
async def test_cached_analytics_expires_after_configured_ttl(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ANALYTICS_CACHE_TTL_SECONDS", 1)
    redis = FakeRedis()
    user_id = uuid4()

    await cache_response(redis, user_id, create_response())
    redis.clock += 1

    assert await get_cached_response(redis, user_id) is None


@pytest.mark.asyncio
async def test_redis_outage_falls_back_without_breaking_cache_callers():
    redis = FakeRedis(unavailable=True)
    user_id = uuid4()

    await cache_response(redis, user_id, create_response())
    assert await get_cached_response(redis, user_id) is None
    await AnalyticsCache.invalidate_user(redis, user_id)
