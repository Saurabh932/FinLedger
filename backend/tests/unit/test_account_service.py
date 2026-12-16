import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.user import User
from app.repositories.account import AccountRepository
from app.schemas.account import AccountCreate, AccountUpdate
from app.services.account import (
    AccountAlreadyClosedError,
    AccountHasBalanceError,
    AccountNotFoundError,
    AccountService,
)


async def create_test_user(session: AsyncSession) -> User:
    user = User(
        full_name="Account Service User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash",
    )
    session.add(user)
    await session.flush()
    return user


async def create_test_account(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    status: str = "active",
    balance: Decimal = Decimal("0.00"),
) -> Account:
    account = await AccountRepository.create(
        session,
        account_number=f"1{uuid.uuid4().int % 10**11:011d}",
        user_id=user_id,
        account_type="savings",
        account_name="Test Savings",
    )
    account.status = status
    account.balance = balance
    if status == "closed":
        account.closed_at = datetime.now(UTC)
        account.closure_reason = "Closed for a unit test"
    await session.flush()
    return account


@pytest.mark.asyncio
async def test_create_account_successfully(db_session: AsyncSession):
    user = await create_test_user(db_session)

    account = await AccountService.create_account(
        db_session,
        user.id,
        AccountCreate(
            account_type="savings",
            account_name="Primary Savings",
        ),
    )

    assert account.id is not None
    assert len(account.account_number) == 12
    assert account.user_id == user.id
    assert account.account_type == "savings"
    assert account.account_name == "Primary Savings"
    assert account.balance == Decimal("0.00")
    assert account.status == "active"


@pytest.mark.asyncio
async def test_get_accounts_returns_user_accounts(db_session: AsyncSession):
    user = await create_test_user(db_session)

    await create_test_account(db_session, user.id)
    await create_test_account(db_session, user.id)

    accounts = await AccountService.get_accounts(db_session, user.id)

    assert len(accounts) == 2


@pytest.mark.asyncio
async def test_get_accounts_excludes_closed_accounts(db_session: AsyncSession):
    user = await create_test_user(db_session)

    await create_test_account(db_session, user.id)
    await create_test_account(db_session, user.id, status="closed")

    accounts = await AccountService.get_accounts(
        db_session,
        user.id,
        include_closed=False,
    )

    assert len(accounts) == 1
    assert accounts[0].status == "active"


@pytest.mark.asyncio
async def test_get_account_rejects_nonexistent_account(
    db_session: AsyncSession,
):
    user = await create_test_user(db_session)

    with pytest.raises(AccountNotFoundError):
        await AccountService.get_account(
            db_session,
            user.id,
            uuid.uuid4(),
        )


@pytest.mark.asyncio
async def test_update_account_successfully(db_session: AsyncSession):
    user = await create_test_user(db_session)
    account = await create_test_account(db_session, user.id)

    updated_account = await AccountService.update_account(
        db_session,
        user.id,
        account.id,
        AccountUpdate(account_name="Updated Savings"),
    )

    assert updated_account.account_name == "Updated Savings"


@pytest.mark.asyncio
async def test_update_closed_account_is_rejected(db_session: AsyncSession):
    user = await create_test_user(db_session)
    account = await create_test_account(db_session, user.id, status="closed")

    with pytest.raises(AccountAlreadyClosedError):
        await AccountService.update_account(
            db_session,
            user.id,
            account.id,
            AccountUpdate(account_name="Updated Name"),
        )


@pytest.mark.asyncio
async def test_close_account_successfully(db_session: AsyncSession):
    user = await create_test_user(db_session)
    account = await create_test_account(db_session, user.id)

    closed_account = await AccountService.close_account(
        db_session,
        user.id,
        account.id,
        "Closing for a unit test",
    )

    assert closed_account.status == "closed"
    assert closed_account.closure_reason == "Closing for a unit test"
    assert closed_account.closed_at is not None


@pytest.mark.asyncio
async def test_close_account_with_nonzero_balance_is_rejected(
    db_session: AsyncSession,
):
    user = await create_test_user(db_session)
    account = await create_test_account(
        db_session,
        user.id,
        balance=Decimal("500.00"),
    )

    with pytest.raises(AccountHasBalanceError):
        await AccountService.close_account(
            db_session,
            user.id,
            account.id,
            "Closing for a unit test",
        )


@pytest.mark.asyncio
async def test_close_already_closed_account_is_rejected(
    db_session: AsyncSession,
):
    user = await create_test_user(db_session)
    account = await create_test_account(db_session, user.id, status="closed")

    with pytest.raises(AccountAlreadyClosedError):
        await AccountService.close_account(
            db_session,
            user.id,
            account.id,
            "Closing for a unit test",
        )
