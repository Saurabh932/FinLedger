import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.journal_transaction import JournalTransaction
from app.models.user import User


async def create_user(db_session):
    user = User(
        full_name="Statement Test User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


@pytest.mark.asyncio
async def test_statement_returns_pdf_for_owned_account(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    headers = await create_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings", "account_name": "Statement test"},
    )
    assert account_response.status_code == 201
    account_id = account_response.json()["id"]

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "500.00"},
    )
    assert deposit_response.status_code == 201
    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": account_id, "amount": "125.00"},
    )
    assert withdrawal_response.status_code == 201
    reversal_response = await client.post(
        f"/api/v1/transactions/{withdrawal_response.json()['id']}/reverse",
        headers={**headers, "Idempotency-Key": "statement-reversal-001"},
    )
    assert reversal_response.status_code == 201
    deposit_created_at = datetime.fromisoformat(deposit_response.json()["created_at"])
    for offset, transaction_id in enumerate(
        [
            deposit_response.json()["id"],
            withdrawal_response.json()["id"],
            reversal_response.json()["id"],
        ]
    ):
        await db_session.execute(
            update(JournalTransaction)
            .where(JournalTransaction.id == uuid.UUID(transaction_id))
            .values(created_at=deposit_created_at + timedelta(seconds=offset))
        )
    await db_session.commit()

    captured_statement = {}

    def capture_statement(**statement):
        captured_statement.update(statement)
        return b"%PDF-test"

    monkeypatch.setattr(
        "app.services.account_statement.build_account_statement_pdf",
        capture_statement,
    )
    statement_date = (
        deposit_created_at.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
    )
    response = await client.get(
        f"/api/v1/accounts/{account_id}/statement.pdf",
        headers=headers,
        params={"date_from": statement_date, "date_to": statement_date},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content == b"%PDF-test"
    assert captured_statement["opening_balance"] == 0
    assert captured_statement["closing_balance"] == 500
    assert [row["type"] for row in captured_statement["rows"]] == [
        "deposit",
        "withdrawal",
        "reversal",
    ]
    assert [row["credit"] for row in captured_statement["rows"]] == [
        500,
        0,
        125,
    ]
    assert [row["debit"] for row in captured_statement["rows"]] == [
        0,
        125,
        0,
    ]


@pytest.mark.asyncio
async def test_statement_is_rendered_as_a_pdf(
    client: AsyncClient,
    db_session,
):
    headers = await create_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    account_id = account_response.json()["id"]
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "25.00"},
    )
    assert deposit_response.status_code == 201

    response = await client.get(
        f"/api/v1/accounts/{account_id}/statement.pdf",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.asyncio
async def test_statement_rejects_another_users_account(
    client: AsyncClient,
    db_session,
):
    owner_headers = await create_user(db_session)
    other_headers = await create_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=owner_headers,
        json={"account_type": "savings"},
    )
    account_id = account_response.json()["id"]

    response = await client.get(
        f"/api/v1/accounts/{account_id}/statement.pdf",
        headers=other_headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_statement_rejects_reversed_date_range(
    client: AsyncClient,
    db_session,
):
    headers = await create_user(db_session)
    account_response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings"},
    )
    account_id = account_response.json()["id"]

    response = await client.get(
        f"/api/v1/accounts/{account_id}/statement.pdf",
        headers=headers,
        params={"date_from": "2026-12-20", "date_to": "2026-12-01"},
    )

    assert response.status_code == 400
