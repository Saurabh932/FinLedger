import asyncio
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.account import Account
from app.models.user import User


async def create_authenticated_user(db_session):
    user = User(
        full_name="Account API User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    token = create_access_token(str(user.id))

    return user, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_create_account(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "account_type": "savings",
            "account_name": "Primary Savings",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["account_type"] == "savings"
    assert data["account_name"] == "Primary Savings"
    assert data["balance"] == "0.00"
    assert data["status"] == "active"
    assert data["id"]
    assert len(data["account_number"]) == 12


@pytest.mark.asyncio
async def test_create_account_rejects_invalid_type(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "investment"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_accounts(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    create_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    assert create_response.status_code == 201

    response = await client.get(
        "/api/v1/accounts",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_get_account_by_id(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    create_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "current"},
    )
    account_id = create_response.json()["id"]

    response = await client.get(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == account_id


@pytest.mark.asyncio
async def test_get_account_rejects_another_users_account(
    client: AsyncClient, db_session
):
    _, owner_headers = await create_authenticated_user(db_session)
    _, another_user_headers = await create_authenticated_user(db_session)

    create_response = await client.post(
        "/api/v1/accounts",
        headers=owner_headers,
        json={"account_type": "savings"},
    )
    account_id = create_response.json()["id"]

    response = await client.get(
        f"/api/v1/accounts/{account_id}",
        headers=another_user_headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_account(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    create_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    account_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"account_name": "Updated Savings"},
    )

    assert response.status_code == 200
    assert response.json()["account_name"] == "Updated Savings"


@pytest.mark.asyncio
async def test_close_account(client: AsyncClient, db_session):
    _, headers = await create_authenticated_user(db_session)

    create_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    account_id = create_response.json()["id"]

    response = await client.patch(
        f"/api/v1/accounts/{account_id}/close",
        headers=headers,
        json={"reason": "Closing this account"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "closed"
    assert response.json()["closure_reason"] == "Closing this account"
    assert response.json()["closed_at"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reason",
    ["", "    ", "nope", "x" * 501],
)
async def test_close_account_rejects_invalid_reason(
    client: AsyncClient,
    db_session,
    reason: str,
):
    _, headers = await create_authenticated_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    account_id = account_response.json()["id"]

    response = await client.patch(
        f"/api/v1/accounts/{account_id}/close",
        headers=headers,
        json={"reason": reason},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_close_account_requires_reason(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )

    response = await client.patch(
        f"/api/v1/accounts/{account_response.json()['id']}/close",
        headers=headers,
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_close_account_is_not_available_to_another_user(
    client: AsyncClient,
    db_session,
):
    _, owner_headers = await create_authenticated_user(db_session)
    _, other_headers = await create_authenticated_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=owner_headers,
        json={"account_type": "savings"},
    )

    response = await client.patch(
        f"/api/v1/accounts/{account_response.json()['id']}/close",
        headers=other_headers,
        json={"reason": "Close someone else's account"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_close_racing_with_deposit_preserves_account_balance_invariant(
    concurrent_client: AsyncClient,
    concurrent_session_factory,
):
    async with concurrent_session_factory() as session:
        user = User(
            full_name="Concurrent Account User",
            email=f"{uuid.uuid4().hex}@finledger.local",
            hashed_password=hash_password("FinLedger@Secure123"),
            role="customer",
            is_active=True,
        )
        session.add(user)
        await session.commit()
        user_id = user.id

    account_response = await concurrent_client.post(
        "/api/v1/accounts",
        headers={"Authorization": f"Bearer {create_access_token(str(user_id))}"},
        json={"account_type": "savings"},
    )
    account_id = account_response.json()["id"]
    headers = {"Authorization": f"Bearer {create_access_token(str(user_id))}"}

    close_response, deposit_response = await asyncio.gather(
        concurrent_client.patch(
            f"/api/v1/accounts/{account_id}/close",
            headers=headers,
            json={"reason": "Closing during concurrent deposit"},
        ),
        concurrent_client.post(
            "/api/v1/transactions/deposit",
            headers=headers,
            json={"account_id": account_id, "amount": "100.00"},
        ),
    )

    assert sorted([close_response.status_code, deposit_response.status_code]) == [
        200,
        409,
    ], f"close={close_response.text}; deposit={deposit_response.text}"

    async with concurrent_session_factory() as session:
        account = await session.scalar(
            select(Account).where(Account.id == uuid.UUID(account_id))
        )
        assert account is not None
        if account.status == "closed":
            assert account.balance == Decimal("0.00")
            assert deposit_response.status_code == 409
        else:
            assert account.balance == Decimal("100.00")
            assert close_response.status_code == 409


@pytest.mark.asyncio
async def test_account_endpoints_require_authentication(
    client: AsyncClient,
):
    response = await client.get("/api/v1/accounts")

    assert response.status_code == 401
