import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.auth import UserRegsiter
from app.services.auth import AuthService, DuplicateEmailError


def make_registration_data() -> UserRegsiter:
    return UserRegsiter(
        full_name="Test User",
        email=f"{uuid.uuid4().hex}@example.com",
        password="FinLedger@Secure123",
    )


@pytest.mark.asyncio
async def test_register_user_successfully(db_session: AsyncSession):
    user_data = make_registration_data()

    user = await AuthService.register_user(db_session, user_data)

    assert user.id is not None
    assert user.full_name == user_data.full_name
    assert user.email == user_data.email
    assert user.hashed_password != user_data.password
    assert user.role == "customer"
    assert user.is_active is True


@pytest.mark.asyncio
async def test_register_user_rejects_duplicate_email(
    db_session: AsyncSession,
):
    user_data = make_registration_data()

    await AuthService.register_user(db_session, user_data)

    with pytest.raises(DuplicateEmailError):
        await AuthService.register_user(db_session, user_data)


@pytest.mark.asyncio
async def test_authenticate_user_with_valid_credentials(
    db_session: AsyncSession,
):
    user_data = make_registration_data()

    registered_user = await AuthService.register_user(
        db_session,
        user_data,
    )

    authenticated_user = await AuthService.authenticate_user(
        db_session,
        user_data.email,
        user_data.password,
    )

    assert authenticated_user is not None
    assert authenticated_user.id == registered_user.id


@pytest.mark.asyncio
async def test_authenticate_user_with_incorrect_password(
    db_session: AsyncSession,
):
    user_data = make_registration_data()

    await AuthService.register_user(db_session, user_data)

    authenticated_user = await AuthService.authenticate_user(
        db_session,
        user_data.email,
        "IncorrectPassword123",
    )

    assert authenticated_user is None


@pytest.mark.asyncio
async def test_authenticate_user_with_nonexistent_email(
    db_session: AsyncSession,
):
    authenticated_user = await AuthService.authenticate_user(
        db_session,
        "nonexistent@finledger.local",
        "FinLedger@Secure123",
    )

    assert authenticated_user is None
