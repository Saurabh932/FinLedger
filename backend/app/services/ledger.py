
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.journal_transaction import JournalTransaction
from app.repositories.journal_transaction import JournalTransactionRepository
from app.repositories.ledger_account import LedgerAccountRepository
from app.repositories.ledger_entry import LedgerEntryRepository

SYSTEM_CASH_ACCOUNT_CODE = "SYS-CASH-INR"
MONEY_PRECISION = Decimal("0.01")
MAX_TRANSACTION_AMOUNT = Decimal("9999999999999.99")


# Domain exceptions


class LedgerError(Exception):
    pass


class InvalidAmountError(LedgerError):
    pass


class AccountNotFoundError(LedgerError):
    pass


class AccountInactiveError(LedgerError):
    pass


class InsufficientFundsError(LedgerError):
    pass


class LedgerAccountNotConfiguredError(LedgerError):
    pass


class SystemAccountNotConfiguredError(LedgerError):
    pass


class SameAccountTransferError(LedgerError):
    pass


class CurrencyMismatchError(LedgerError):
    pass


class UnbalancedTransactionError(LedgerError):
    pass


class IdempotencyConflictError(LedgerError):
    pass


class LedgerService:

    @staticmethod
    def _validate_amount(amount: Decimal) -> None:
        if not isinstance(amount, Decimal) or not amount.is_finite():
            raise InvalidAmountError("Amount must be a valid decimal.")

        if amount <= 0:
            raise InvalidAmountError("Amount must be greater than zero.")

        if amount > MAX_TRANSACTION_AMOUNT:
            raise InvalidAmountError("Amount exceeds the supported limit.")

        if amount != amount.quantize(MONEY_PRECISION):
            raise InvalidAmountError(
                "Amount cannot have more than two decimal places."
            )

    @staticmethod
    async def _get_customer_account(
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
    ) -> Account:
        result = await session.execute(
            select(Account)
            .where(
                Account.id == account_id,
                Account.user_id == user_id,
            )
            .with_for_update()
        )

        account = result.scalar_one_or_none()

        if account is None:
            raise AccountNotFoundError("Account not found.")

        if account.status != "active":
            raise AccountInactiveError("Account is not active.")

        return account

    @staticmethod
    async def _get_transfer_accounts(
        session: AsyncSession,
        source_id: UUID,
        destination_id: UUID,
        user_id: UUID,
    ) -> tuple[Account, Account]:

        if source_id == destination_id:
            raise SameAccountTransferError(
                "Source and destination accounts must be different."
            )

        # Lock accounts in a consistent order to reduce deadlocks.
        account_ids = sorted([source_id, destination_id])

        result = await session.execute(
            select(Account)
            .where(
                Account.id.in_(account_ids),
            )
            .order_by(Account.id)
            .with_for_update()
        )

        accounts = {
            account.id: account
            for account in result.scalars().all()
        }

        if len(accounts) != 2:
            raise AccountNotFoundError("One or both accounts were not found.")

        source = accounts[source_id]
        destination = accounts[destination_id]

        if source.user_id != user_id:
            raise AccountNotFoundError("One or both accounts were not found.")

        if source.status != "active" or destination.status != "active":
            raise AccountInactiveError("Both accounts must be active.")

        if source.currency != destination.currency:
            raise CurrencyMismatchError(
                "Source and destination currencies must match."
            )

        return source, destination

    @staticmethod
    async def _get_customer_ledger_account(
        session: AsyncSession,
        account: Account,
    ):
        ledger_account = await LedgerAccountRepository.get_by_account_id(
            session,
            account.id,
        )

        if ledger_account is None:
            raise LedgerAccountNotConfiguredError(
                "Customer ledger account is not configured."
            )

        if ledger_account.currency != account.currency:
            raise CurrencyMismatchError(
                "Customer account and ledger currencies do not match."
            )

        return ledger_account

    @staticmethod
    async def _get_system_cash_account(
        session: AsyncSession,
        currency: str,
    ):
        if currency != "INR":
            raise CurrencyMismatchError(
                "Only INR transactions are currently supported."
            )

        ledger_account = await LedgerAccountRepository.get_system_account(
            session,
            SYSTEM_CASH_ACCOUNT_CODE,
        )

        if ledger_account is None:
            raise SystemAccountNotConfiguredError(
                "System cash ledger account is not configured."
            )

        if ledger_account.currency != currency:
            raise CurrencyMismatchError(
                "System cash account currency does not match."
            )

        return ledger_account

    @staticmethod
    async def _validate_balance(
        session: AsyncSession,
        transaction_id: UUID,
    ) -> None:
        debits, credits = (
            await LedgerEntryRepository.get_transaction_totals(
                session,
                transaction_id,
            )
        )

        if debits != credits:
            raise UnbalancedTransactionError(
                "Transaction debits and credits do not balance."
            )

        if debits <= 0:
            raise UnbalancedTransactionError(
                "Transaction must contain valid ledger entries."
            )

    @staticmethod
    async def deposit(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        amount: Decimal,
        description: str | None = None,
        idempotency_key: str | None = None,
        request_fingerprint: str | None = None,
    ) -> JournalTransaction:

        try:
            existing = await LedgerService._check_idempotency(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing

            LedgerService._validate_amount(amount)

            account = await LedgerService._get_customer_account(
                session, account_id, user_id
            )

            customer_ledger = (
                await LedgerService._get_customer_ledger_account(
                    session, account
                )
            )

            cash_ledger = await LedgerService._get_system_cash_account(
                session, account.currency
            )

            transaction = await JournalTransactionRepository.create(
                session,
                transaction_type="deposit",
                created_by=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                description=description,
            )

            # Deposit: Debit Cash, Credit Customer Liability.
            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=cash_ledger.id,
                entry_type="debit",
                amount=amount,
            )

            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=customer_ledger.id,
                entry_type="credit",
                amount=amount,
            )

            account.balance += amount

            await LedgerService._validate_balance(
                session, transaction.id
            )

            await session.commit()
            await session.refresh(transaction)

            return transaction

        except IntegrityError:
            existing = await LedgerService._recover_idempotency_race(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing
            raise
        except Exception:
            await session.rollback()
            raise

    @staticmethod
    async def withdrawal(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID,
        amount: Decimal,
        description: str | None = None,
        idempotency_key: str | None = None,
        request_fingerprint: str | None = None,
    ) -> JournalTransaction:

        try:
            existing = await LedgerService._check_idempotency(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing

            LedgerService._validate_amount(amount)

            account = await LedgerService._get_customer_account(
                session, account_id, user_id
            )

            if account.balance < amount:
                raise InsufficientFundsError(
                    "Insufficient account balance."
                )

            customer_ledger = (
                await LedgerService._get_customer_ledger_account(
                    session, account
                )
            )

            cash_ledger = await LedgerService._get_system_cash_account(
                session, account.currency
            )

            transaction = await JournalTransactionRepository.create(
                session,
                transaction_type="withdrawal",
                created_by=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                description=description,
            )

            # Withdrawal: Debit Customer Liability, Credit Cash.
            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=customer_ledger.id,
                entry_type="debit",
                amount=amount,
            )

            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=cash_ledger.id,
                entry_type="credit",
                amount=amount,
            )

            account.balance -= amount

            await LedgerService._validate_balance(
                session, transaction.id
            )

            await session.commit()
            await session.refresh(transaction)

            return transaction

        except IntegrityError:
            existing = await LedgerService._recover_idempotency_race(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing
            raise
        except Exception:
            await session.rollback()
            raise

    @staticmethod
    async def transfer(
        session: AsyncSession,
        *,
        user_id: UUID,
        source_account_id: UUID,
        destination_account_id: UUID,
        amount: Decimal,
        description: str | None = None,
        idempotency_key: str | None = None,
        request_fingerprint: str | None = None,
    ) -> JournalTransaction:

        try:
            existing = await LedgerService._check_idempotency(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing

            LedgerService._validate_amount(amount)

            source, destination = (
                await LedgerService._get_transfer_accounts(
                    session,
                    source_account_id,
                    destination_account_id,
                    user_id,
                )
            )

            if source.balance < amount:
                raise InsufficientFundsError(
                    "Insufficient balance in source account."
                )

            source_ledger = (
                await LedgerService._get_customer_ledger_account(
                    session, source
                )
            )

            destination_ledger = (
                await LedgerService._get_customer_ledger_account(
                    session, destination
                )
            )

            transaction = await JournalTransactionRepository.create(
                session,
                transaction_type="transfer",
                created_by=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
                description=description,
            )

            # Transfer: Debit Source Liability, Credit Destination Liability.
            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=source_ledger.id,
                entry_type="debit",
                amount=amount,
            )

            await LedgerEntryRepository.create(
                session,
                transaction_id=transaction.id,
                ledger_account_id=destination_ledger.id,
                entry_type="credit",
                amount=amount,
            )

            source.balance -= amount
            destination.balance += amount

            await LedgerService._validate_balance(
                session, transaction.id
            )

            await session.commit()
            await session.refresh(transaction)

            return transaction

        except IntegrityError:
            existing = await LedgerService._recover_idempotency_race(
                session,
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                return existing
            raise
        except Exception:
            await session.rollback()
            raise

    
    @staticmethod
    async def _check_idempotency(
        session: AsyncSession,
        *,
        user_id: UUID,
        idempotency_key: str | None,
        request_fingerprint: str | None,
    ) -> JournalTransaction | None:
        if not idempotency_key:
            return None

        existing = await JournalTransactionRepository.get_by_idempotency_key(
            session,
            created_by=user_id,
            idempotency_key=idempotency_key,
        )

        if existing is None:
            return None

        if existing.request_fingerprint != request_fingerprint:
            raise IdempotencyConflictError(
                "Idempotency key was already used with a different request."
            )

        return existing

    @staticmethod
    async def _recover_idempotency_race(
        session: AsyncSession,
        *,
        user_id: UUID,
        idempotency_key: str | None,
        request_fingerprint: str | None,
    ) -> JournalTransaction | None:
        await session.rollback()

        if not idempotency_key:
            return None

        existing = await JournalTransactionRepository.get_by_idempotency_key(
            session,
            created_by=user_id,
            idempotency_key=idempotency_key,
        )

        if existing is None:
            return None

        if existing.request_fingerprint != request_fingerprint:
            raise IdempotencyConflictError(
                "Idempotency key was already used with a different request."
            )

        return existing