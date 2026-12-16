from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.journal_transaction import JournalTransaction
from app.models.ledger_account import LedgerAccount
from app.models.ledger_entry import LedgerEntry

ZERO = Decimal("0.00")


class AnalyticsRepository:
    @staticmethod
    def _local_midnight(value: date, timezone: str) -> datetime:
        return datetime.combine(value, time.min, tzinfo=ZoneInfo(timezone))

    @staticmethod
    def _transaction_rows(
        *,
        user_id: UUID,
        account_id: UUID | None,
        previous_start: datetime,
        current_end_exclusive: datetime,
    ):
        original_transaction = JournalTransaction.__table__.alias(
            "original_transaction"
        )
        original_type = select(
            original_transaction.c.transaction_type
        ).where(
            original_transaction.c.id
            == JournalTransaction.reversal_of_id
        ).scalar_subquery()

        statement = (
            select(
                JournalTransaction.id.label("id"),
                JournalTransaction.reference.label("reference"),
                JournalTransaction.transaction_type.label("transaction_type"),
                func.coalesce(
                    original_type,
                    JournalTransaction.transaction_type,
                ).label("effective_type"),
                original_type.label("original_type"),
                JournalTransaction.reversal_of_id.label("reversal_of_id"),
                JournalTransaction.description.label("description"),
                JournalTransaction.created_at.label("created_at"),
                LedgerAccount.currency.label("currency"),
                func.max(LedgerEntry.amount).label("amount"),
                func.coalesce(
                    func.sum(
                        case(
                            (LedgerEntry.entry_type == "credit", LedgerEntry.amount),
                            else_=ZERO,
                        )
                    ),
                    ZERO,
                ).label("customer_credits"),
                func.coalesce(
                    func.sum(
                        case(
                            (LedgerEntry.entry_type == "debit", LedgerEntry.amount),
                            else_=ZERO,
                        )
                    ),
                    ZERO,
                ).label("customer_debits"),
            )
            .join(
                LedgerEntry,
                LedgerEntry.transaction_id == JournalTransaction.id,
            )
            .join(
                LedgerAccount,
                LedgerAccount.id == LedgerEntry.ledger_account_id,
            )
            .join(Account, Account.id == LedgerAccount.account_id)
            .where(
                Account.user_id == user_id,
                LedgerAccount.is_system.is_(False),
                JournalTransaction.status == "posted",
                JournalTransaction.created_at >= previous_start,
                JournalTransaction.created_at < current_end_exclusive,
            )
        )
        if account_id is not None:
            statement = statement.where(Account.id == account_id)

        return statement.group_by(
            JournalTransaction.id,
            original_type,
            LedgerAccount.currency,
        ).cte("scoped_transactions")

    @staticmethod
    async def get_currencies(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None,
    ) -> list[str]:
        statement = (
            select(LedgerAccount.currency)
            .join(Account, Account.id == LedgerAccount.account_id)
            .where(
                Account.user_id == user_id,
                LedgerAccount.is_system.is_(False),
            )
            .distinct()
            .order_by(LedgerAccount.currency)
        )
        if account_id is not None:
            statement = statement.where(Account.id == account_id)

        result = await session.execute(statement)
        return list(result.scalars().all())

    @staticmethod
    async def get_aggregates(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: date,
        date_to: date,
        previous_date_from: date,
        interval: Literal["week", "month"],
        timezone: str,
    ) -> list[dict[str, object]]:
        previous_start = AnalyticsRepository._local_midnight(
            previous_date_from,
            timezone,
        )
        current_start = AnalyticsRepository._local_midnight(
            date_from,
            timezone,
        )
        current_end_exclusive = AnalyticsRepository._local_midnight(
            date_to + timedelta(days=1),
            timezone,
        )
        transactions = AnalyticsRepository._transaction_rows(
            user_id=user_id,
            account_id=account_id,
            previous_start=previous_start,
            current_end_exclusive=current_end_exclusive,
        )

        is_current = transactions.c.created_at >= current_start
        bucket_start = case(
            (
                is_current,
                func.date_trunc(
                    interval,
                    transactions.c.created_at.op("AT TIME ZONE")(timezone),
                ),
            ),
            else_=None,
        )
        period_label = case(
            (is_current, literal("current")),
            else_=literal("previous"),
        )
        money_in = case(
            (
                transactions.c.transaction_type == "deposit",
                transactions.c.amount,
            ),
            (
                (transactions.c.transaction_type == "reversal")
                & (transactions.c.original_type == "withdrawal"),
                transactions.c.amount,
            ),
            else_=ZERO,
        )
        money_out = case(
            (
                transactions.c.transaction_type == "withdrawal",
                transactions.c.amount,
            ),
            (
                (transactions.c.transaction_type == "reversal")
                & (transactions.c.original_type == "deposit"),
                transactions.c.amount,
            ),
            else_=ZERO,
        )
        is_transfer = transactions.c.effective_type == "transfer"
        transfer_volume = case(
            (
                is_transfer
                & (transactions.c.transaction_type == "reversal"),
                -transactions.c.amount,
            ),
            (is_transfer, transactions.c.amount),
            else_=ZERO,
        )
        transfer_in = case(
            (is_transfer, transactions.c.customer_credits),
            else_=ZERO,
        )
        transfer_out = case(
            (is_transfer, transactions.c.customer_debits),
            else_=ZERO,
        )

        statement = (
            select(
                period_label.label("period"),
                bucket_start.label("bucket_start"),
                transactions.c.currency,
                transactions.c.transaction_type,
                func.count(transactions.c.id).label("transaction_count"),
                func.coalesce(func.sum(transactions.c.amount), ZERO).label(
                    "total_amount"
                ),
                func.coalesce(func.sum(money_in), ZERO).label("money_in"),
                func.coalesce(func.sum(money_out), ZERO).label("money_out"),
                func.coalesce(func.sum(transfer_volume), ZERO).label(
                    "transfer_volume"
                ),
                func.coalesce(func.sum(transfer_in), ZERO).label("transfer_in"),
                func.coalesce(func.sum(transfer_out), ZERO).label("transfer_out"),
            )
            .group_by(
                period_label,
                bucket_start,
                transactions.c.currency,
                transactions.c.transaction_type,
            )
            .order_by(
                period_label,
                bucket_start,
                transactions.c.currency,
                transactions.c.transaction_type,
            )
        )
        result = await session.execute(statement)
        return [dict(row._mapping) for row in result.all()]

    @staticmethod
    async def get_largest_transactions(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: date,
        date_to: date,
        timezone: str,
        limit_per_currency: int = 5,
    ) -> list[dict[str, object]]:
        current_start = AnalyticsRepository._local_midnight(
            date_from,
            timezone,
        )
        current_end_exclusive = AnalyticsRepository._local_midnight(
            date_to + timedelta(days=1),
            timezone,
        )
        transactions = AnalyticsRepository._transaction_rows(
            user_id=user_id,
            account_id=account_id,
            previous_start=current_start,
            current_end_exclusive=current_end_exclusive,
        )
        ranking = (
            select(
                transactions,
                func.row_number()
                .over(
                    partition_by=transactions.c.currency,
                    order_by=(
                        transactions.c.amount.desc(),
                        transactions.c.created_at.desc(),
                        transactions.c.id,
                    ),
                )
                .label("rank"),
            )
            .where(
                transactions.c.created_at >= current_start,
                transactions.c.created_at < current_end_exclusive,
            )
            .subquery("ranked_transactions")
        )
        statement = (
            select(ranking)
            .where(ranking.c.rank <= limit_per_currency)
            .order_by(
                ranking.c.currency,
                ranking.c.rank,
            )
        )
        result = await session.execute(statement)
        return [dict(row._mapping) for row in result.all()]
