import asyncio
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import structlog
from celery import Task  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.celery_app import celery_app
from app.core.config import get_settings
from app.models.statement_export_job import StatementExportJob, StatementExportStatus
from app.services.account import AccountNotFoundError
from app.services.account_statement import AccountStatementService

logger = structlog.get_logger(__name__)
settings = get_settings()


def _session_factory() -> tuple[async_sessionmaker[AsyncSession], AsyncEngine]:
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        poolclass=NullPool,
    )
    return (
        async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
        ),
        engine,
    )


def _artifact_path(job_id: UUID) -> Path:
    return settings.STATEMENT_EXPORT_DIR / f"{job_id}.pdf"


async def _claim_job(
    session_factory: async_sessionmaker[AsyncSession],
    job_id: UUID,
) -> tuple[UUID, UUID, date | None, date | None] | None:
    async with session_factory() as session:
        result = await session.execute(
            select(StatementExportJob)
            .where(StatementExportJob.id == job_id)
            .with_for_update()
        )
        job = result.scalar_one_or_none()
        if job is None or job.status != "queued":
            return None
        if job.attempt_count >= settings.STATEMENT_EXPORT_MAX_ATTEMPTS:
            job.status = "failed"
            job.failure_code = "attempts_exhausted"
            job.completed_at = datetime.now(UTC)
            await session.commit()
            return None

        job.status = "processing"
        job.attempt_count += 1
        job.started_at = datetime.now(UTC)
        job.failure_code = None
        await session.commit()
        return job.user_id, job.account_id, job.date_from, job.date_to


async def _set_job_state(
    session_factory: async_sessionmaker[AsyncSession],
    job_id: UUID,
    *,
    status: StatementExportStatus,
    failure_code: str | None = None,
) -> None:
    async with session_factory() as session:
        result = await session.execute(
            select(StatementExportJob)
            .where(StatementExportJob.id == job_id)
            .with_for_update()
        )
        job = result.scalar_one_or_none()
        if job is None:
            return

        if job.status in {"completed", "failed", "expired"}:
            return
        if status == "completed" and job.status != "processing":
            return

        job.status = status
        job.failure_code = failure_code
        if status == "completed":
            now = datetime.now(UTC)
            job.completed_at = now
            job.expires_at = now + timedelta(
                days=settings.STATEMENT_EXPORT_RETENTION_DAYS
            )
        elif status == "queued":
            job.started_at = None
        elif status in {"failed", "expired"}:
            job.completed_at = datetime.now(UTC)
        await session.commit()


async def _generate_statement_export(job_id: UUID) -> None:
    session_factory, engine = _session_factory()
    try:
        job_data = await _claim_job(session_factory, job_id)
        if job_data is None:
            return
        user_id, account_id, date_from, date_to = job_data

        async with session_factory() as session:
            _, pdf = await AccountStatementService.generate(
                session,
                user_id=user_id,
                account_id=account_id,
                date_from=date_from,
                date_to=date_to,
            )

        target = _artifact_path(job_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{job_id}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(pdf)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

        await _set_job_state(session_factory, job_id, status="completed")
    except AccountNotFoundError:
        await _set_job_state(
            session_factory,
            job_id,
            status="failed",
            failure_code="account_not_found",
        )
    finally:
        await engine.dispose()


async def _expire_completed_jobs() -> int:
    session_factory, engine = _session_factory()
    expired_count = 0
    try:
        async with session_factory() as session:
            result = await session.execute(
                select(StatementExportJob).where(
                    StatementExportJob.status.in_(("completed", "expired")),
                    StatementExportJob.expires_at <= datetime.now(UTC),
                )
            )
            jobs = list(result.scalars().all())
            for job in jobs:
                try:
                    _artifact_path(job.id).unlink(missing_ok=True)
                except OSError:
                    logger.error(
                        "statement_export_artifact_cleanup_failed",
                        job_id=str(job.id),
                        error_type="OSError",
                    )
                    continue
                if job.status != "expired":
                    job.status = "expired"
                    expired_count += 1
            await session.commit()
        return expired_count
    finally:
        await engine.dispose()


async def _recover_pending_jobs() -> list[str]:
    session_factory, engine = _session_factory()
    now = datetime.now(UTC)
    recovery_cutoff = now - timedelta(minutes=10)
    queued_cutoff = now - timedelta(minutes=1)
    try:
        async with session_factory() as session:
            result = await session.execute(
                select(StatementExportJob)
                .where(
                    (
                        (StatementExportJob.status == "queued")
                        & (StatementExportJob.created_at <= queued_cutoff)
                    )
                    | (
                        (StatementExportJob.status == "processing")
                        & (StatementExportJob.started_at <= recovery_cutoff)
                    )
                )
                .with_for_update(skip_locked=True)
            )
            jobs = list(result.scalars().all())
            job_ids: list[str] = []
            for job in jobs:
                if job.status == "processing":
                    if job.attempt_count >= settings.STATEMENT_EXPORT_MAX_ATTEMPTS:
                        job.status = "failed"
                        job.failure_code = "attempts_exhausted"
                        job.completed_at = now
                        continue
                    job.status = "queued"
                    job.started_at = None
                job_ids.append(str(job.id))
            await session.commit()
            return job_ids
    finally:
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="app.tasks.statement_exports.generate_statement_export",
    max_retries=settings.STATEMENT_EXPORT_MAX_ATTEMPTS - 1,
    ignore_result=True,
)
def generate_statement_export(self: Task, job_id: str) -> None:
    parsed_job_id = UUID(job_id)
    try:
        asyncio.run(_generate_statement_export(parsed_job_id))
    except Exception as exc:
        logger.error(
            "statement_export_generation_failed",
            job_id=job_id,
            error_type=type(exc).__name__,
        )
        session_factory, engine = _session_factory()
        try:
            if self.request.retries >= self.max_retries:
                asyncio.run(
                    _set_job_state(
                        session_factory,
                        parsed_job_id,
                        status="failed",
                        failure_code="generation_failed",
                    )
                )
                raise
            asyncio.run(
                _set_job_state(
                    session_factory,
                    parsed_job_id,
                    status="queued",
                    failure_code="generation_retrying",
                )
            )
        finally:
            asyncio.run(engine.dispose())
        raise self.retry(
            exc=exc,
            countdown=min(2 ** (self.request.retries + 1), 60),
        ) from exc


@celery_app.task(
    name="app.tasks.statement_exports.expire_completed_jobs",
    ignore_result=True,
)
def expire_completed_jobs() -> int:
    return asyncio.run(_expire_completed_jobs())


@celery_app.task(
    name="app.tasks.statement_exports.recover_pending_jobs",
    ignore_result=True,
)
def recover_pending_jobs() -> int:
    job_ids = asyncio.run(_recover_pending_jobs())
    for job_id in job_ids:
        generate_statement_export.apply_async(args=[job_id])
    return len(job_ids)
