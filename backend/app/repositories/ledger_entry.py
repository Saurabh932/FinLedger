from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ledger_entry import LedgerEntry


class LedgerEntryRepository:

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        transaction_id: UUID,
        ledger_account_id: UUID,
        entry_type: str,
        amount: Decimal,
    ) -> LedgerEntry:
        entry = LedgerEntry(
            transaction_id=transaction_id,
            ledger_account_id=ledger_account_id,
            entry_type=entry_type,
            amount=amount,
        )

        session.add(entry)
        await session.flush()

        return entry

    @staticmethod
    async def get_transaction_totals(
        session: AsyncSession,
        transaction_id: UUID,
    ) -> tuple[Decimal, Decimal]:
        result = await session.execute(
            select(
                func.coalesce(
                    func.sum(
                        LedgerEntry.amount
                    ).filter(LedgerEntry.entry_type == "debit"),
                    0,
                ).label("total_debits"),
                func.coalesce(
                    func.sum(
                        LedgerEntry.amount
                    ).filter(LedgerEntry.entry_type == "credit"),
                    0,
                ).label("total_credits"),
            ).where(LedgerEntry.transaction_id == transaction_id)
        )

        row = result.one()

        return (
            Decimal(str(row.total_debits)),
            Decimal(str(row.total_credits)),
        )

    @staticmethod
    async def get_by_transaction(
        session: AsyncSession,
        transaction_id: UUID,
    ) -> list[LedgerEntry]:
        result = await session.execute(
            select(LedgerEntry)
            .where(LedgerEntry.transaction_id == transaction_id)
            .order_by(LedgerEntry.created_at.asc())
        )

        return list(result.scalars().all())