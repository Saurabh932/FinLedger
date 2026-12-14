r"""Safely create repeatable Feature 4 data for the designated test user.

From Windows CMD, run a no-write preview:
    cd /d D:\Switch-Resume-Projects\FinLedger\backend
    .venv\Scripts\python.exe -m scripts.seed_feature4_test_data --dry-run

After verifying the target and plan, execute:
    .venv\Scripts\python.exe -m scripts.seed_feature4_test_data --apply

The script never deletes data or changes balances directly. Account creation uses
AccountService and all money movement uses LedgerService with stable
idempotency keys, so a rerun does not post duplicate transactions.
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.endpoints.transactions import create_request_fingerprint
from app.core.config import get_settings
from app.models.account import Account
from app.models.user import User
from app.schemas.account import AccountCreate
from app.schemas.transaction import DepositRequest, TransferRequest, WithdrawalRequest
from app.services.account import AccountService
from app.services.ledger import LedgerService

TARGET_EMAIL = "saurabhmandhalkar03@gmail.com"
PRIMARY_ACCOUNT_NAME = "Testing Savings"
SECONDARY_ACCOUNT_NAME = "Transfer Testing"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the plan without creating accounts or transactions (default).",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Create the missing account and idempotent test transactions.",
    )
    return parser.parse_args()


def choose_accounts(accounts: list[Account]) -> tuple[Account, Account | None]:
    active_accounts = sorted(accounts, key=lambda account: (account.created_at, str(account.id)))
    primary = next(
        (
            account
            for account in active_accounts
            if (account.account_name or "").casefold() == PRIMARY_ACCOUNT_NAME.casefold()
        ),
        active_accounts[0],
    )
    secondary = next(
        (
            account
            for account in active_accounts
            if account.id != primary.id
            and (account.account_name or "").casefold()
            == SECONDARY_ACCOUNT_NAME.casefold()
        ),
        None,
    )
    if secondary is None:
        secondary = next(
            (account for account in active_accounts if account.id != primary.id),
            None,
        )
    return primary, secondary


def print_account(account: Account) -> None:
    print(
        f"account={account.account_name or account.account_type}"
        f"|{account.account_number}|{account.currency} {account.balance}"
        f"|{account.status}"
    )


async def apply_test_transactions(
    session: AsyncSession,
    user_id,
    primary: Account,
    secondary: Account,
) -> None:
    deposit_primary = DepositRequest(
        account_id=primary.id,
        amount=Decimal("10000.00"),
        description="Feature 4 test data: primary deposit",
    )
    deposit_secondary = DepositRequest(
        account_id=secondary.id,
        amount=Decimal("5000.00"),
        description="Feature 4 test data: transfer account deposit",
    )
    withdrawal = WithdrawalRequest(
        account_id=primary.id,
        amount=Decimal("2000.00"),
        description="Feature 4 test data: withdrawal",
    )
    transfer_request = TransferRequest(
        source_account_id=primary.id,
        destination_account_id=secondary.id,
        amount=Decimal("1500.00"),
        description="Feature 4 test data: between-account transfer",
    )

    transactions = [
        (
            "deposit",
            "feature4-seed-v1-deposit-primary-10000",
            deposit_primary,
            {
                "user_id": user_id,
                "account_id": primary.id,
                "amount": deposit_primary.amount,
                "description": deposit_primary.description,
            },
        ),
        (
            "deposit",
            "feature4-seed-v1-deposit-transfer-5000",
            deposit_secondary,
            {
                "user_id": user_id,
                "account_id": secondary.id,
                "amount": deposit_secondary.amount,
                "description": deposit_secondary.description,
            },
        ),
        (
            "withdrawal",
            "feature4-seed-v1-withdrawal-primary-2000",
            withdrawal,
            {
                "user_id": user_id,
                "account_id": primary.id,
                "amount": withdrawal.amount,
                "description": withdrawal.description,
            },
        ),
        (
            "transfer",
            "feature4-seed-v1-transfer-primary-1500",
            transfer_request,
            {
                "user_id": user_id,
                "source_account_id": primary.id,
                "destination_account_id": secondary.id,
                "amount": transfer_request.amount,
                "description": transfer_request.description,
            },
        ),
    ]

    for operation, idempotency_key, payload, service_args in transactions:
        service_args["idempotency_key"] = idempotency_key
        service_args["request_fingerprint"] = create_request_fingerprint(
            operation, payload
        )
        service = {
            "deposit": LedgerService.deposit,
            "withdrawal": LedgerService.withdrawal,
            "transfer": LedgerService.transfer,
        }[operation]
        transaction = await service(session, **service_args)
        print(
            f"transaction={transaction.transaction_type}"
            f"|{transaction.reference}|{transaction.status}"
        )

    await session.refresh(primary)
    await session.refresh(secondary)


async def run_seed(apply: bool) -> None:
    engine = create_async_engine(
        get_settings().DATABASE_URL,
        pool_pre_ping=True,
    )
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            user_result = await session.execute(
                select(User.id, User.email).where(User.email == TARGET_EMAIL)
            )
            user = user_result.one_or_none()
            if user is None:
                raise RuntimeError(f"Target user was not found: {TARGET_EMAIL}")

            accounts = await AccountService.get_accounts(
                session,
                user.id,
                include_closed=False,
            )
            if not accounts:
                raise RuntimeError(
                    "Target user has no active account; refusing to create "
                    "financial test data without an existing account."
                )

            primary, secondary = choose_accounts(accounts)
            print(f"target_user={user.email}|{user.id}")
            print("existing_active_accounts:")
            for account in accounts:
                print_account(account)

            if not apply:
                if secondary is None:
                    print(
                        f"planned_account=savings|{SECONDARY_ACCOUNT_NAME}"
                    )
                else:
                    print("selected_transfer_accounts:")
                    print_account(primary)
                    print_account(secondary)
                print(
                    "planned_transactions=deposit 10000.00, deposit 5000.00, "
                    "withdrawal 2000.00, transfer 1500.00"
                )
                print("dry_run=true|no database changes made")
                return

            if secondary is None:
                account_name = SECONDARY_ACCOUNT_NAME
                if (primary.account_name or "").casefold() == account_name.casefold():
                    account_name = "Feature 4 Transfer Testing"
                secondary = await AccountService.create_account(
                    session,
                    user.id,
                    AccountCreate(
                        account_type="savings",
                        account_name=account_name,
                    ),
                )
                print("created_account:")
                print_account(secondary)

            print("selected_transfer_accounts:")
            print_account(primary)
            print_account(secondary)
            await apply_test_transactions(
                session,
                user.id,
                primary,
                secondary,
            )
            print("final_accounts:")
            print_account(primary)
            print_account(secondary)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    arguments = parse_args()
    asyncio.run(run_seed(apply=arguments.apply))
