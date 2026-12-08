import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.account import AccountRepository


@pytest.mark.asyncio
async def test_create_account(db_session: AsyncSession):
    user = User(
        full_name="Test User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash"
    )
    db_session.add(user)
    await db_session.flush()

    account = await AccountRepository.create(
        db_session,
        account_number=f"1{uuid.uuid4().int % 10*11:011d}",
        user_id=user.id,
        account_type="savings",
        account_name="Primary Savings"
    )

    assert account.id is not None
    assert account.user_id == user.id
    assert account.account_type == "savings"
    assert account.account_name == "Primary Savings"
    assert account.balance == 0
    assert account.status == "active"


@pytest.mark.asyncio
async def test_get_account_by_id_and_user(db_session: AsyncSession):
    user = User(
        full_name="Account Owner",
        email = f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash"
    )
    db_session.add(user)
    await db_session.flush()

    account = await AccountRepository.create(
        db_session,
        account_number=f"1{uuid.uuid4().int % 10**11:011d}",
        user_id=user.id,
        account_type="savings",
        account_name="Savings",
    )

    result = await AccountRepository.get_by_id_and_user(
        db_session, account.id, user.id
    )

    assert result is not None
    assert result.id == account.id


@pytest.mark.asyncio
async def test_get_account_rejects_different_user(db_session: AsyncSession):
    owner = User(
        full_name="Owner",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash",
    )
    another_user = User(
        full_name="Another User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash",
    )
    db_session.add_all([owner, another_user])
    await db_session.flush()

    account = await AccountRepository.create(
        db_session,
        account_number=f"1{uuid.uuid4().int % 10**11:011d}",
        user_id=owner.id,
        account_type="savings",
        account_name="Savings",
    )

    result = await AccountRepository.get_by_id_and_user(
        db_session, account.id, another_user.id
    )

    assert result is None


@pytest.mark.asyncio
async def test_get_all_accounts_by_user(db_session: AsyncSession):
    user = User(
        full_name="Account Owner",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash",
    )
    db_session.add(user)
    await db_session.flush()

    await AccountRepository.create(
        db_session,
        account_number=f"1{uuid.uuid4().int % 10**11:011d}",
        user_id=user.id,
        account_type="savings",
        account_name="Savings",
    )
    await AccountRepository.create(
        db_session,
        account_number=f"1{uuid.uuid4().int % 10**11:011d}",
        user_id=user.id,
        account_type="current",
        account_name="Current",
    )

    accounts = await AccountRepository.get_all_by_user(
        db_session, user.id
    )

    assert len(accounts) == 2
