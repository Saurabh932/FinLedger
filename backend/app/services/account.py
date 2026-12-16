import secrets
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.ledger_account import LedgerAccount
from app.repositories.account import AccountRepository
from app.schemas.account import AccountCreate, AccountUpdate


class AccountNotFoundError(Exception):
    pass


class AccountAlreadyClosedError(Exception):
    pass


class AccountHasBalanceError(Exception):
    pass


class AccountNumberGenerationError(Exception):
    pass


class AccountService:
    MAX_ACCOUNT_NUMBER_ATTEMPTS = 5

    @staticmethod
    async def _generate_account_number(session: AsyncSession) -> str:
        for _ in range(AccountService.MAX_ACCOUNT_NUMBER_ATTEMPTS):
            account_number = "".join(str(secrets.randbelow(10)) for _ in range(12))

            existing = await AccountRepository.get_by_account_number(
                session, account_number
            )

            if existing is None:
                return account_number

        raise AccountNumberGenerationError("Unable to generate a unique account number")

    @staticmethod
    async def create_account(
        session: AsyncSession,
        user_id: UUID,
        account_data: AccountCreate,
    ) -> Account:
        try:
            account_number = await AccountService._generate_account_number(session)

            # 1. Create and flush the customer account.
            account = await AccountRepository.create(
                session,
                account_number=account_number,
                user_id=user_id,
                account_type=account_data.account_type,
                account_name=account_data.account_name,
            )

            # 2. Create its corresponding liability ledger account.
            ledger_account = LedgerAccount(
                code=f"CUS-{account.id.hex.upper()}",
                name=f"Customer Liability - {account.account_number}",
                account_type="liability",
                account_id=account.id,
                currency=account.currency,
                is_system=False,
            )

            session.add(ledger_account)
            await session.flush()

            # 3. Commit both records together.
            await session.commit()

            await session.refresh(account)

            return account

        except Exception:
            await session.rollback()
            raise

    @staticmethod
    async def get_accounts(
        session: AsyncSession, user_id: UUID, *, include_closed: bool = True
    ) -> list[Account]:
        return await AccountRepository.get_all_by_user(
            session, user_id, include_closed=include_closed
        )

    @staticmethod
    async def get_account(
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        *,
        for_update: bool = False,
    ) -> Account:
        account = await AccountRepository.get_by_id_and_user(
            session,
            account_id,
            user_id,
            for_update=for_update,
        )

        if account is None:
            raise AccountNotFoundError("Account not Found")

        return account

    @staticmethod
    async def update_account(
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        account_data: AccountUpdate,
    ) -> Account:
        try:
            account = await AccountService.get_account(session, user_id, account_id)

            if account.status == "closed":
                raise AccountAlreadyClosedError("Closed account cannot be updated")

            account = await AccountRepository.update(
                session, account, account_name=account_data.account_name
            )

            await session.commit()
            await session.refresh(account)

            return account

        except Exception:
            await session.rollback()
            raise

    @staticmethod
    async def close_account(
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        reason: str,
    ) -> Account:
        try:
            account = await AccountService.get_account(
                session,
                user_id,
                account_id,
                for_update=True,
            )

            if account.status == "closed":
                raise AccountAlreadyClosedError("Account is already closed")

            if not isinstance(reason, str):
                raise TypeError("A closure reason is required")
            reason = reason.strip()
            if not 5 <= len(reason) <= 500:
                raise ValueError("Closure reason must be 5 to 500 characters")

            if account.balance != Decimal("0.00"):
                raise AccountHasBalanceError(
                    "Account must have zero balance before closing"
                )

            account = await AccountRepository.close(
                session,
                account,
                reason=reason,
                closed_at=datetime.now(UTC),
            )

            await session.commit()
            await session.refresh(account)

            return account

        except Exception:
            await session.rollback()
            raise
