import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.statement_export_job import StatementExportJob
from app.models.user import User


async def create_user(db_session, name: str) -> tuple[uuid.UUID, dict[str, str]]:
    user = User(
        full_name=name,
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user.id, {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


async def create_account(
    client: AsyncClient,
    headers: dict[str, str],
) -> str:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.asyncio
async def test_statement_export_is_idempotent_and_user_scoped(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    dispatches: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        "app.api.v1.endpoints.accounts.celery_app.send_task",
        lambda task_name, args: dispatches.append(tuple(args)),
    )
    _, owner_headers = await create_user(db_session, "Statement owner")
    _, other_headers = await create_user(db_session, "Statement other")
    account_id = await create_account(client, owner_headers)
    endpoint = f"/api/v1/accounts/{account_id}/statement-exports"
    headers = {**owner_headers, "Idempotency-Key": "statement-job-001"}
    payload = {"date_from": "2026-01-01", "date_to": "2026-01-31"}

    created = await client.post(endpoint, headers=headers, json=payload)
    repeated = await client.post(endpoint, headers=headers, json=payload)

    assert created.status_code == 202
    assert repeated.status_code == 200
    assert repeated.json()["id"] == created.json()["id"]
    assert len(dispatches) == 2
    assert (await client.get(endpoint, headers=owner_headers)).json()["items"][0][
        "id"
    ] == created.json()["id"]
    assert (
        await client.get(
            f"{endpoint}/{created.json()['id']}",
            headers=other_headers,
        )
    ).status_code == 404

    conflict = await client.post(
        endpoint,
        headers=headers,
        json={"date_from": "2026-02-01"},
    )
    assert conflict.status_code == 409


@pytest.mark.asyncio
async def test_statement_export_rejects_invalid_range_and_missing_idempotency_key(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_user(db_session, "Statement validation")
    account_id = await create_account(client, headers)
    endpoint = f"/api/v1/accounts/{account_id}/statement-exports"

    invalid_range = await client.post(
        endpoint,
        headers={**headers, "Idempotency-Key": "invalid-range"},
        json={"date_from": "2026-02-01", "date_to": "2026-01-01"},
    )
    missing_key = await client.post(endpoint, headers=headers, json={})

    assert invalid_range.status_code == 422
    assert missing_key.status_code == 422
    assert "input" not in missing_key.text
    assert missing_key.headers["x-request-id"]


@pytest.mark.asyncio
async def test_queue_outage_keeps_job_retryable_by_idempotency_key(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    _, headers = await create_user(db_session, "Statement queue outage")
    account_id = await create_account(client, headers)
    endpoint = f"/api/v1/accounts/{account_id}/statement-exports"
    request_headers = {**headers, "Idempotency-Key": "queue-retry-001"}

    def fail_dispatch(*args, **kwargs):
        raise OSError("broker unavailable")

    monkeypatch.setattr(
        "app.api.v1.endpoints.accounts.celery_app.send_task",
        fail_dispatch,
    )

    unavailable = await client.post(
        endpoint,
        headers=request_headers,
        json={},
    )
    assert unavailable.status_code == 503

    dispatches: list[str] = []
    monkeypatch.setattr(
        "app.api.v1.endpoints.accounts.celery_app.send_task",
        lambda task_name, args: dispatches.extend(args),
    )
    retried = await client.post(
        endpoint,
        headers=request_headers,
        json={},
    )

    assert retried.status_code == 200
    assert dispatches == [retried.json()["id"]]
    jobs = await client.get(endpoint, headers=headers)
    assert len(jobs.json()["items"]) == 1


@pytest.mark.asyncio
async def test_statement_export_download_requires_completed_job(
    client: AsyncClient,
    db_session,
    tmp_path: Path,
    monkeypatch,
):
    user_id, headers = await create_user(db_session, "Statement download")
    account_id = await create_account(client, headers)
    job = StatementExportJob(
        user_id=user_id,
        account_id=uuid.UUID(account_id),
        idempotency_key="statement-download-001",
        request_fingerprint="a" * 64,
        status="completed",
        attempt_count=1,
        completed_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db_session.add(job)
    await db_session.flush()
    monkeypatch.setattr(
        "app.api.v1.endpoints.accounts.get_settings",
        lambda: type("TestSettings", (), {"STATEMENT_EXPORT_DIR": tmp_path})(),
    )

    pending = StatementExportJob(
        user_id=job.user_id,
        account_id=job.account_id,
        idempotency_key="statement-download-002",
        request_fingerprint="b" * 64,
        status="queued",
        attempt_count=0,
    )
    db_session.add(pending)
    await db_session.flush()
    expired = StatementExportJob(
        user_id=job.user_id,
        account_id=job.account_id,
        idempotency_key="statement-download-003",
        request_fingerprint="c" * 64,
        status="completed",
        attempt_count=1,
        completed_at=datetime.now(UTC) - timedelta(days=8),
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    db_session.add(expired)
    await db_session.flush()
    pending_response = await client.get(
        f"/api/v1/accounts/{account_id}/statement-exports/{pending.id}/download",
        headers=headers,
    )
    assert pending_response.status_code == 409
    expired_response = await client.get(
        f"/api/v1/accounts/{account_id}/statement-exports/{expired.id}",
        headers=headers,
    )
    assert expired_response.status_code == 200
    assert expired_response.json()["status"] == "expired"

    artifact = tmp_path / f"{job.id}.pdf"
    artifact.write_bytes(b"%PDF-test")
    response = await client.get(
        f"/api/v1/accounts/{account_id}/statement-exports/{job.id}/download",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.content == b"%PDF-test"
    assert response.headers["cache-control"] == "no-store"
