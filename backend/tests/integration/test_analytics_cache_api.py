from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from redis.exceptions import RedisError

from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.main import app
from app.models.user import User
from app.repositories.analytics import AnalyticsRepository


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.unavailable = False

    def _ensure_available(self) -> None:
        if self.unavailable:
            raise RedisError("Redis unavailable")

    async def get(self, key: str) -> str | None:
        self._ensure_available()
        return self.values.get(key)

    async def set(self, key: str, value: str, *, ex: int) -> None:
        self._ensure_available()
        self.values[key] = value

    async def incr(self, key: str) -> int:
        self._ensure_available()
        value = int(self.values.get(key, "0")) + 1
        self.values[key] = str(value)
        return value

    async def delete(self, key: str) -> int:
        self._ensure_available()
        return int(self.values.pop(key, None) is not None)


@pytest.mark.asyncio
async def test_analytics_cache_hit_and_transaction_invalidation(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    user = User(
        full_name="Analytics Cache User",
        email=f"{uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    headers = {"Authorization": f"Bearer {create_access_token(str(user.id))}"}

    fake_redis = FakeRedis()
    monkeypatch.setattr(app.state, "redis", fake_redis, raising=False)
    query_counts = {"currencies": 0, "aggregates": 0, "largest": 0}
    original_methods = {
        "currencies": AnalyticsRepository.get_currencies,
        "aggregates": AnalyticsRepository.get_aggregates,
        "largest": AnalyticsRepository.get_largest_transactions,
    }

    for name, method in original_methods.items():
        async def counted(*args, _name=name, _method=method, **kwargs):
            query_counts[_name] += 1
            return await _method(*args, **kwargs)

        monkeypatch.setattr(
            AnalyticsRepository,
            {
                "currencies": "get_currencies",
                "aggregates": "get_aggregates",
                "largest": "get_largest_transactions",
            }[name],
            staticmethod(counted),
        )

    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    assert account_response.status_code == 201
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    params = {"date_from": today, "date_to": today}

    first = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params=params,
    )
    second = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params=params,
    )
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert query_counts == {"currencies": 1, "aggregates": 1, "largest": 1}

    deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_response.json()["id"],
            "amount": "125.00",
        },
    )
    assert deposit.status_code == 201

    after_write = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params=params,
    )
    assert after_write.status_code == 200
    assert query_counts == {"currencies": 2, "aggregates": 2, "largest": 2}
    assert after_write.json() != first.json()

    fake_redis.unavailable = True
    outage_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_response.json()["id"],
            "amount": "25.00",
        },
    )
    assert outage_deposit.status_code == 201
