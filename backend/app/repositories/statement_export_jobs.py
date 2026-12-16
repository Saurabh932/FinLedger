from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement_export_job import StatementExportJob


class StatementExportJobRepository:
    @staticmethod
    async def get_by_idempotency_key(
        session: AsyncSession,
        *,
        user_id: UUID,
        idempotency_key: str,
    ) -> StatementExportJob | None:
        result = await session.execute(
            select(StatementExportJob).where(
                StatementExportJob.user_id == user_id,
                StatementExportJob.idempotency_key == idempotency_key,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_for_user(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        job_id: UUID,
    ) -> StatementExportJob | None:
        result = await session.execute(
            select(StatementExportJob).where(
                StatementExportJob.id == job_id,
                StatementExportJob.user_id == user_id,
                StatementExportJob.account_id == account_id,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def list_for_account(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        limit: int,
    ) -> list[StatementExportJob]:
        result = await session.execute(
            select(StatementExportJob)
            .where(
                StatementExportJob.user_id == user_id,
                StatementExportJob.account_id == account_id,
            )
            .order_by(StatementExportJob.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
