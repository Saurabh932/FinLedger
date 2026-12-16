from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.journal_transaction import JournalTransaction
from app.models.ledger_account import LedgerAccount
from app.models.ledger_entry import LedgerEntry


class AccountStatementRepository:
    @staticmethod
    async def get_entries(
        session: AsyncSession,
        *,
        account_id: UUID,
        user_id: UUID,
    ) -> tuple[Account, list[tuple[JournalTransaction, LedgerEntry]]] | None:
        result = await session.execute(
            select(Account, JournalTransaction, LedgerEntry)
            .outerjoin(
                LedgerAccount,
                (LedgerAccount.account_id == Account.id)
                & LedgerAccount.is_system.is_(False),
            )
            .outerjoin(
                LedgerEntry,
                LedgerEntry.ledger_account_id == LedgerAccount.id,
            )
            .outerjoin(
                JournalTransaction,
                JournalTransaction.id == LedgerEntry.transaction_id,
            )
            .where(
                Account.id == account_id,
                Account.user_id == user_id,
            )
            .order_by(
                JournalTransaction.created_at.asc().nulls_first(),
                LedgerEntry.created_at.asc().nulls_first(),
                LedgerEntry.id.asc().nulls_first(),
            )
        )
        rows = result.all()
        if not rows:
            return None

        account = rows[0][0]
        entries = [
            (transaction, entry)
            for _, transaction, entry in rows
            if transaction is not None and entry is not None
        ]
        return account, entries
