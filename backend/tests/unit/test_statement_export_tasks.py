import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from celery.exceptions import Retry
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.account import Account
from app.models.statement_export_job import StatementExportJob
from app.models.user import User
from app.tasks import statement_exports


class FakeEngine:
    async def dispose(self) -> None:
        return None


async def create_job(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    status: str = "queued",
    attempt_count: int = 0,
    started_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> StatementExportJob:
    async with session_factory() as session:
        user = User(
            full_name="Statement Worker User",
            email=f"{uuid4().hex}@finledger.local",
            hashed_password="test-hash",
        )
        session.add(user)
        await session.flush()
        account = Account(
            account_number=f"{uuid4().int % 10**12:012d}",
            user_id=user.id,
            account_type="savings",
            currency="INR",
            balance=0,
            status="active",
        )
        session.add(account)
        await session.flush()
        job = StatementExportJob(
            user_id=user.id,
            account_id=account.id,
            idempotency_key=uuid4().hex,
            request_fingerprint="a" * 64,
            status=status,
            attempt_count=attempt_count,
            started_at=started_at,
            completed_at=datetime.now(UTC) if status == "completed" else None,
            expires_at=expires_at,
        )
        session.add(job)
        await session.commit()
        return job


@pytest.mark.asyncio
async def test_duplicate_delivery_claims_a_job_only_once(
    concurrent_session_factory,
):
    job = await create_job(concurrent_session_factory)

    claims = await asyncio.gather(
        statement_exports._claim_job(concurrent_session_factory, job.id),
        statement_exports._claim_job(concurrent_session_factory, job.id),
    )

    assert sum(claim is not None for claim in claims) == 1
    async with concurrent_session_factory() as session:
        stored_job = await session.get(StatementExportJob, job.id)
        assert stored_job is not None
        assert stored_job.status == "processing"
        assert stored_job.attempt_count == 1


@pytest.mark.asyncio
async def test_worker_stores_pdf_and_retention_expiry(
    concurrent_session_factory,
    tmp_path: Path,
    monkeypatch,
):
    job = await create_job(concurrent_session_factory)
    monkeypatch.setattr(statement_exports.settings, "STATEMENT_EXPORT_DIR", tmp_path)
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (concurrent_session_factory, FakeEngine()),
    )

    async def generate(*args, **kwargs):
        return None, b"%PDF-test"

    monkeypatch.setattr(
        statement_exports.AccountStatementService,
        "generate",
        staticmethod(generate),
    )
    await statement_exports._generate_statement_export(job.id)

    async with concurrent_session_factory() as session:
        stored_job = await session.get(StatementExportJob, job.id)
        assert stored_job is not None
        assert stored_job.status == "completed"
        assert stored_job.expires_at is not None
        assert stored_job.expires_at > datetime.now(UTC)
    assert (tmp_path / f"{job.id}.pdf").read_bytes() == b"%PDF-test"


@pytest.mark.asyncio
async def test_worker_marks_missing_account_as_permanent_failure(
    concurrent_session_factory,
    monkeypatch,
):
    job = await create_job(concurrent_session_factory)
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (concurrent_session_factory, FakeEngine()),
    )

    async def missing_account(*args, **kwargs):
        raise statement_exports.AccountNotFoundError

    monkeypatch.setattr(
        statement_exports.AccountStatementService,
        "generate",
        staticmethod(missing_account),
    )
    await statement_exports._generate_statement_export(job.id)

    async with concurrent_session_factory() as session:
        stored_job = await session.get(StatementExportJob, job.id)
        assert stored_job is not None
        assert stored_job.status == "failed"
        assert stored_job.failure_code == "account_not_found"


def test_task_retries_generation_errors_with_bounded_failure_state(
    monkeypatch,
):
    job_id = str(uuid4())
    state_changes: list[tuple[str, str | None]] = []

    async def fail_generation(parsed_id):
        raise OSError("temporary file storage failure")

    async def record_state(_session_factory, _job_id, *, status, failure_code=None):
        state_changes.append((status, failure_code))

    monkeypatch.setattr(
        statement_exports, "_generate_statement_export", fail_generation
    )
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (None, FakeEngine()),
    )
    monkeypatch.setattr(statement_exports, "_set_job_state", record_state)

    task = statement_exports.generate_statement_export._get_current_object()
    task.push_request(
        args=(job_id,),
        kwargs={},
        retries=0,
        called_directly=False,
        is_eager=True,
    )
    try:
        with pytest.raises(Retry):
            task.run(job_id)
    finally:
        task.pop_request()

    assert state_changes == [("queued", "generation_retrying")]


def test_task_marks_job_failed_after_final_retry(monkeypatch):
    job_id = str(uuid4())
    state_changes: list[tuple[str, str | None]] = []

    async def fail_generation(parsed_id):
        raise OSError("temporary file storage failure")

    async def record_state(_session_factory, _job_id, *, status, failure_code=None):
        state_changes.append((status, failure_code))

    monkeypatch.setattr(statement_exports, "_generate_statement_export", fail_generation)
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (None, FakeEngine()),
    )
    monkeypatch.setattr(statement_exports, "_set_job_state", record_state)
    task = statement_exports.generate_statement_export._get_current_object()
    task.push_request(
        args=(job_id,),
        kwargs={},
        retries=task.max_retries,
        called_directly=False,
        is_eager=True,
    )
    try:
        with pytest.raises(OSError):
            task.run(job_id)
    finally:
        task.pop_request()

    assert state_changes == [("failed", "generation_failed")]


@pytest.mark.asyncio
async def test_expiry_cleanup_removes_artifact_and_marks_job(
    concurrent_session_factory,
    tmp_path: Path,
    monkeypatch,
):
    job = await create_job(
        concurrent_session_factory,
        status="completed",
        attempt_count=1,
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    monkeypatch.setattr(statement_exports.settings, "STATEMENT_EXPORT_DIR", tmp_path)
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (concurrent_session_factory, FakeEngine()),
    )
    artifact = tmp_path / f"{job.id}.pdf"
    artifact.write_bytes(b"%PDF-test")

    assert await statement_exports._expire_completed_jobs() == 1
    assert not artifact.exists()
    async with concurrent_session_factory() as session:
        stored_job = await session.get(StatementExportJob, job.id)
        assert stored_job is not None
        assert stored_job.status == "expired"


@pytest.mark.asyncio
async def test_recovery_requeues_stale_jobs_and_fails_exhausted_jobs(
    concurrent_session_factory,
    monkeypatch,
):
    now = datetime.now(UTC)
    queued = await create_job(concurrent_session_factory)
    stale = await create_job(
        concurrent_session_factory,
        status="processing",
        attempt_count=1,
        started_at=now - timedelta(minutes=20),
    )
    exhausted = await create_job(
        concurrent_session_factory,
        status="processing",
        attempt_count=statement_exports.settings.STATEMENT_EXPORT_MAX_ATTEMPTS,
        started_at=now - timedelta(minutes=20),
    )
    async with concurrent_session_factory() as session:
        await session.execute(
            update(StatementExportJob)
            .where(StatementExportJob.id == queued.id)
            .values(created_at=now - timedelta(minutes=2))
        )
        await session.commit()
    monkeypatch.setattr(
        statement_exports,
        "_session_factory",
        lambda: (concurrent_session_factory, FakeEngine()),
    )

    recovered_ids = await statement_exports._recover_pending_jobs()

    assert set(recovered_ids) == {str(queued.id), str(stale.id)}
    async with concurrent_session_factory() as session:
        requeued = await session.scalars(
            select(StatementExportJob).where(
                StatementExportJob.id.in_([queued.id, stale.id])
            )
        )
        assert {job.status for job in requeued} == {"queued"}
        exhausted_job = await session.get(StatementExportJob, exhausted.id)
        assert exhausted_job is not None
        assert exhausted_job.status == "failed"
        assert exhausted_job.failure_code == "attempts_exhausted"
