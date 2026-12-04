import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.user import UserRepository


@pytest.mark.asyncio
async def test_create_user(db_session: AsyncSession):
    user = await UserRepository.create(
        db_session,
        full_name="Test User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password="test-hash",
    )

    assert user.id is not None
    assert user.full_name == "Test User"
    assert user.role == "customer"
    assert user.is_active is True


@pytest.mark.asyncio
async def test_get_user_by_email(db_session: AsyncSession):
    email = f"{uuid.uuid4().hex}@finledger.local"

    created_user = await UserRepository.create(
        db_session,
        full_name="Email Test User",
        email=email,
        hashed_password="test-hash",
    )

    found_user = await UserRepository.get_by_email(
        db_session,
        email,
    )

    assert found_user is not None
    assert found_user.id == created_user.id
    assert found_user.email == email


@pytest.mark.asyncio
async def test_get_user_by_email_returns_none_when_not_found(
    db_session: AsyncSession,
):
    result = await UserRepository.get_by_email(
        db_session,
        "nonexistent@finledger.local",
    )

    assert result is None


@pytest.mark.asyncio
async def test_get_user_by_id(db_session: AsyncSession):
    email = f"{uuid.uuid4().hex}@finledger.local"

    created_user = await UserRepository.create(
        db_session,
        full_name="ID Test User",
        email=email,
        hashed_password="test-hash",
    )

    found_user = await UserRepository.get_by_id(
        db_session,
        created_user.id,
    )

    assert found_user is not None
    assert found_user.id == created_user.id
    assert found_user.full_name == "ID Test User"


@pytest.mark.asyncio
async def test_get_user_by_id_returns_none_when_not_found(
    db_session: AsyncSession,
):
    result = await UserRepository.get_by_id(
        db_session,
        uuid.uuid4(),
    )

    assert result is None
