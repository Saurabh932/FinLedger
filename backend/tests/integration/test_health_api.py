import pytest
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app, create_app


class ProbeRedis:
    def __init__(self) -> None:
        self.available = True

    async def ping(self) -> bool:
        if not self.available:
            raise RedisError("unavailable")
        return True


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    response = await client.get(
        "/api/v1/health",
        headers={"X-Request-ID": "health-test-001"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "Healthy!",
        "application": "FinLedger",
        "version": "0.1.0",
    }
    assert response.headers["x-request-id"] == "health-test-001"


@pytest.mark.asyncio
async def test_readiness_reports_database_redis_and_worker(
    client: AsyncClient,
    monkeypatch,
):
    redis = ProbeRedis()
    monkeypatch.setattr(app.state, "redis", redis, raising=False)
    monkeypatch.setattr(
        "app.api.v1.endpoints.health._worker_is_available",
        lambda: True,
    )

    ready = await client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["dependencies"] == {
        "database": "connected",
        "redis": "connected",
        "worker": "connected",
    }

    redis.available = False
    unavailable = await client.get("/api/v1/health/ready")
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"]["dependencies"]["redis"] == "unavailable"


@pytest.mark.asyncio
async def test_metrics_requires_bearer_token_and_reports_job_metrics(
    db_session,
    monkeypatch,
):
    settings = get_settings()
    token = "test-metrics-token-for-local-integration-tests"
    monkeypatch.setattr(settings, "METRICS_BEARER_TOKEN", token)
    metrics_app = create_app()

    async def override_get_db():
        yield db_session

    metrics_app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=metrics_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauthorized = await client.get("/metrics")
        assert unauthorized.status_code == 401

        authorized = await client.get(
            "/metrics",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert authorized.status_code == 200
    assert "finledger_statement_export_jobs" in authorized.text
    assert authorized.headers["x-request-id"]
