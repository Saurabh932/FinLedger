import hashlib
import json
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement_export_job import StatementExportJob
from app.repositories.statement_export_jobs import StatementExportJobRepository


class StatementExportIdempotencyConflictError(Exception):
    pass


async def expire_if_overdue(
    session: AsyncSession,
    job: StatementExportJob,
) -> None:
    if (
        job.status == "completed"
        and job.expires_at is not None
        and job.expires_at <= datetime.now(UTC)
    ):
        job.status = "expired"
        await session.commit()


class StatementExportJobService:
    @staticmethod
    def request_fingerprint(
        *,
        account_id: UUID,
        date_from: date | None,
        date_to: date | None,
    ) -> str:
        request = {
            "account_id": str(account_id),
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
        }
        return hashlib.sha256(
            json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    @classmethod
    async def create_or_get(
        cls,
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        idempotency_key: str,
        date_from: date | None,
        date_to: date | None,
    ) -> tuple[StatementExportJob, bool]:
        fingerprint = cls.request_fingerprint(
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
        )
        existing = await StatementExportJobRepository.get_by_idempotency_key(
            session,
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if existing is not None:
            if existing.request_fingerprint != fingerprint:
                raise StatementExportIdempotencyConflictError
            return existing, False

        job = StatementExportJob(
            user_id=user_id,
            account_id=account_id,
            idempotency_key=idempotency_key,
            request_fingerprint=fingerprint,
            date_from=date_from,
            date_to=date_to,
        )
        session.add(job)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing = await StatementExportJobRepository.get_by_idempotency_key(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
            )
            if existing is None:
                raise
            if existing.request_fingerprint != fingerprint:
                raise StatementExportIdempotencyConflictError
            return existing, False

        await session.refresh(job)
        return job, True

    @staticmethod
    async def get_for_user(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        job_id: UUID,
    ) -> StatementExportJob | None:
        return await StatementExportJobRepository.get_for_user(
            session,
            user_id=user_id,
            account_id=account_id,
            job_id=job_id,
        )

    @staticmethod
    async def list_for_account(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        limit: int,
    ) -> list[StatementExportJob]:
        return await StatementExportJobRepository.list_for_account(
            session,
            user_id=user_id,
            account_id=account_id,
            limit=limit,
        )
