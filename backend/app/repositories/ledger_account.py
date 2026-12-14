from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ledger_account import LedgerAccount


class LedgerAccountRepository:

    @staticmethod
    async def get_by_account_id(
        session: AsyncSession,
        account_id: UUID,
        *,
        for_update: bool = False,
    ) -> LedgerAccount | None:
        query = select(LedgerAccount).where(
            LedgerAccount.account_id == account_id,
            LedgerAccount.is_system.is_(False),
            LedgerAccount.is_active.is_(True),
        )

        if for_update:
            query = query.with_for_update()

        result = await session.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_system_account(
        session: AsyncSession,
        code: str,
    ) -> LedgerAccount | None:
        result = await session.execute(
            select(LedgerAccount).where(
                LedgerAccount.code == code,
                LedgerAccount.is_system.is_(True),
                LedgerAccount.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()