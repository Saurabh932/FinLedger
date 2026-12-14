
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.journal_transaction import JournalTransaction
from app.models.ledger_account import LedgerAccount
from app.models.ledger_entry import LedgerEntry


class TransactionHistoryRepository:

    @staticmethod
    def _transaction_amount():
        return (
            select(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .where(
                LedgerEntry.transaction_id == JournalTransaction.id,
                LedgerEntry.entry_type == "debit",
            )
            .scalar_subquery()
        )

    @staticmethod
    def _user_transaction_exists(user_id: UUID, account_id: UUID | None = None):
        query = (
            select(LedgerEntry.id)
            .join(
                LedgerAccount,
                LedgerEntry.ledger_account_id == LedgerAccount.id,
            )
            .join(
                Account,
                LedgerAccount.account_id == Account.id,
            )
            .where(
                LedgerEntry.transaction_id == JournalTransaction.id,
                Account.user_id == user_id,
            )
        )

        if account_id is not None:
            query = query.where(Account.id == account_id)

        return query.exists()

    @staticmethod
    async def get_transactions(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None = None,
        transaction_type: str | None = None,
        search: str | None = None,
        min_amount: Decimal | None = None,
        max_amount: Decimal | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[JournalTransaction, Decimal]], int]:

        amount_expression = TransactionHistoryRepository._transaction_amount()

        query = (
            select(JournalTransaction, amount_expression.label("amount"))
            .where(
                TransactionHistoryRepository._user_transaction_exists(
                    user_id, account_id
                )
            )
        )

        if transaction_type:
            query = query.where(
                JournalTransaction.transaction_type == transaction_type
            )

        if search:
            search_term = f"%{search.strip()}%"
            query = query.where(
                JournalTransaction.reference.ilike(search_term)
                | JournalTransaction.description.ilike(search_term)
            )

        if date_from:
            query = query.where(JournalTransaction.created_at >= date_from)

        if date_to:
            query = query.where(JournalTransaction.created_at <= date_to)

        if min_amount is not None:
            query = query.where(amount_expression >= min_amount)

        if max_amount is not None:
            query = query.where(amount_expression <= max_amount)

        count_query = select(func.count()).select_from(
            query.order_by(None).subquery()
        )
        total_result = await session.execute(count_query)
        total = total_result.scalar_one()

        sort_columns = {
            "created_at": JournalTransaction.created_at,
            "transaction_type": JournalTransaction.transaction_type,
            "reference": JournalTransaction.reference,
            "amount": amount_expression,
        }

        sort_column = sort_columns.get(sort_by, JournalTransaction.created_at)

        if sort_order == "asc":
            query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(sort_column.desc())

        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await session.execute(query)

        return list(result.all()), total

    @staticmethod
    async def get_summary(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> dict[str, int | Decimal]:
        amount_expression = TransactionHistoryRepository._transaction_amount()

        query = (
            select(
                JournalTransaction.transaction_type,
                func.count(JournalTransaction.id),
                func.coalesce(func.sum(amount_expression), Decimal("0.00")),
            )
            .where(
                TransactionHistoryRepository._user_transaction_exists(
                    user_id, account_id
                )
            )
        )

        if date_from:
            query = query.where(JournalTransaction.created_at >= date_from)

        if date_to:
            query = query.where(JournalTransaction.created_at <= date_to)

        query = query.group_by(JournalTransaction.transaction_type)

        result = await session.execute(query)

        summary: dict[str, int | Decimal] = {
            "total_transactions": 0,
            "total_deposits": Decimal("0.00"),
            "total_withdrawals": Decimal("0.00"),
            "total_transfers": Decimal("0.00"),
            "total_reversals": Decimal("0.00"),
        }

        for transaction_type, count, amount in result.all():
            summary["total_transactions"] += count
            summary[f"total_{transaction_type}s"] = amount

        return summary

    @staticmethod
    async def get_transaction_detail(
        session: AsyncSession,
        *,
        transaction_id: UUID,
        user_id: UUID,
    ) -> tuple[
        JournalTransaction,
        Decimal,
        list[tuple[LedgerEntry, Account]],
        str | None,
    ] | None:
        amount_expression = TransactionHistoryRepository._transaction_amount()

        transaction_query = (
            select(JournalTransaction, amount_expression.label("amount"))
            .where(
                JournalTransaction.id == transaction_id,
                TransactionHistoryRepository._user_transaction_exists(user_id),
            )
        )

        result = await session.execute(transaction_query)
        transaction_row = result.one_or_none()

        if transaction_row is None:
            return None

        transaction, amount = transaction_row

        entries_query = (
            select(LedgerEntry, Account)
            .join(
                LedgerAccount,
                LedgerEntry.ledger_account_id == LedgerAccount.id,
            )
            .join(Account, LedgerAccount.account_id == Account.id)
            .where(
                LedgerEntry.transaction_id == transaction_id,
                Account.user_id == user_id,
            )
            .order_by(LedgerEntry.created_at.asc())
        )

        entries_result = await session.execute(entries_query)

        if transaction.reversal_of_id is not None:
            related_query = select(JournalTransaction.reference).where(
                JournalTransaction.id == transaction.reversal_of_id
            )
        else:
            related_query = select(JournalTransaction.reference).where(
                JournalTransaction.reversal_of_id == transaction.id
            )

        related_result = await session.execute(related_query)

        return (
            transaction,
            amount,
            [
                (entry, account)
                for entry, account in entries_result.all()
            ],
            related_result.scalar_one_or_none(),
        )