from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.repositories.account_statement import AccountStatementRepository
from app.services.account import AccountNotFoundError
from app.services.account_statement_pdf import (
    AccountStatementRow,
    build_account_statement_pdf,
)

STATEMENT_TIMEZONE = ZoneInfo("Asia/Kolkata")


class AccountStatementService:
    @staticmethod
    async def generate(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        date_from: date | None,
        date_to: date | None,
    ) -> tuple[Account, bytes]:
        statement_data = await AccountStatementRepository.get_entries(
            session,
            account_id=account_id,
            user_id=user_id,
        )
        if statement_data is None:
            raise AccountNotFoundError("Account not found")

        account, entries = statement_data

        def delta(entry) -> Decimal:
            return entry.amount if entry.entry_type == "credit" else -entry.amount

        requested_start = (
            datetime.combine(date_from, time.min, tzinfo=STATEMENT_TIMEZONE)
            if date_from
            else account.created_at
        )
        end_exclusive = (
            datetime.combine(
                date_to + timedelta(days=1),
                time.min,
                tzinfo=STATEMENT_TIMEZONE,
            )
            if date_to
            else None
        )

        all_movement = sum(
            (delta(entry) for _, entry in entries),
            Decimal("0.00"),
        )
        opening_at_account_creation = account.balance - all_movement
        if end_exclusive is not None and end_exclusive <= account.created_at:
            opening_balance = Decimal("0.00")
            period_entries = []
        else:
            start = max(requested_start, account.created_at)
            opening_balance = opening_at_account_creation + sum(
                (
                    delta(entry)
                    for transaction, entry in entries
                    if transaction.created_at < start
                ),
                Decimal("0.00"),
            )

            period_entries = [
                (transaction, entry)
                for transaction, entry in entries
                if transaction.created_at >= start
                and (end_exclusive is None or transaction.created_at < end_exclusive)
            ]

        running_balance = opening_balance
        rows: list[AccountStatementRow] = []
        for transaction, entry in period_entries:
            amount_delta = delta(entry)
            running_balance += amount_delta
            rows.append(
                {
                    "date": transaction.created_at.astimezone(
                        STATEMENT_TIMEZONE
                    ).strftime("%Y-%m-%d %H:%M"),
                    "reference": transaction.reference,
                    "type": transaction.transaction_type,
                    "description": transaction.description or "",
                    "debit": (
                        entry.amount if entry.entry_type == "debit" else Decimal("0.00")
                    ),
                    "credit": (
                        entry.amount
                        if entry.entry_type == "credit"
                        else Decimal("0.00")
                    ),
                    "balance": running_balance,
                }
            )

        pdf = build_account_statement_pdf(
            account=account,
            date_from=date_from,
            date_to=date_to,
            opening_balance=opening_balance,
            closing_balance=running_balance,
            rows=rows,
        )
        return account, pdf
