import asyncio
import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.account import Account
from app.models.journal_transaction import JournalTransaction
from app.models.ledger_entry import LedgerEntry
from app.models.user import User
from app.services.ledger import LedgerService


async def create_authenticated_user(db_session):
    user = User(
        full_name="Ledger API User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()

    token = create_access_token(str(user.id))
    return user, {"Authorization": f"Bearer {token}"}


async def create_account(client: AsyncClient, headers: dict) -> str:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "account_type": "savings",
            "account_name": "Ledger Test Account",
        },
    )

    assert response.status_code == 201, response.text
    return response.json()["id"]


async def get_account(db_session, account_id: str) -> Account:
    result = await db_session.execute(select(Account).where(Account.id == account_id))
    return result.scalar_one()


async def get_transaction_entries(db_session, transaction_id: str):
    result = await db_session.execute(
        select(LedgerEntry).where(LedgerEntry.transaction_id == transaction_id)
    )
    return list(result.scalars().all())


def assert_balanced_entries(entries: list[LedgerEntry]):
    assert len(entries) == 2

    debits = sum(
        (entry.amount for entry in entries if entry.entry_type == "debit"),
        Decimal("0.00"),
    )
    credits = sum(
        (entry.amount for entry in entries if entry.entry_type == "credit"),
        Decimal("0.00"),
    )

    assert debits > Decimal("0.00")
    assert debits == credits


@pytest.mark.parametrize("origin", get_settings().CORS_ORIGINS)
@pytest.mark.asyncio
async def test_cors_preflight_allows_idempotency_key(
    client: AsyncClient,
    origin: str,
):
    response = await client.options(
        "/api/v1/transactions/deposit",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,idempotency-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "idempotency-key" in response.headers["access-control-allow-headers"].lower()


@pytest.mark.asyncio
async def test_deposit_creates_balanced_journal_entries(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    response = await client.post(
        "/api/v1/transactions/deposit",
        headers={
            **headers,
            "Idempotency-Key": "deposit-test-001",
        },
        json={
            "account_id": account_id,
            "amount": "1000.00",
            "description": "Initial deposit",
        },
    )

    assert response.status_code == 201, response.text

    transaction = response.json()
    assert transaction["transaction_type"] == "deposit"
    assert transaction["status"] == "posted"

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("1000.00")

    entries = await get_transaction_entries(
        db_session,
        transaction["id"],
    )
    assert_balanced_entries(entries)

    assert any(
        entry.entry_type == "debit" and entry.amount == Decimal("1000.00")
        for entry in entries
    )
    assert any(
        entry.entry_type == "credit" and entry.amount == Decimal("1000.00")
        for entry in entries
    )


@pytest.mark.asyncio
async def test_withdrawal_creates_balanced_journal_entries(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "1000.00",
        },
    )
    assert deposit_response.status_code == 201

    response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers={
            **headers,
            "Idempotency-Key": "withdrawal-test-001",
        },
        json={
            "account_id": account_id,
            "amount": "400.00",
            "description": "ATM withdrawal",
        },
    )

    assert response.status_code == 201, response.text

    transaction = response.json()
    assert transaction["transaction_type"] == "withdrawal"
    assert transaction["status"] == "posted"

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("600.00")

    entries = await get_transaction_entries(
        db_session,
        transaction["id"],
    )
    assert_balanced_entries(entries)

    assert any(
        entry.entry_type == "debit" and entry.amount == Decimal("400.00")
        for entry in entries
    )
    assert any(
        entry.entry_type == "credit" and entry.amount == Decimal("400.00")
        for entry in entries
    )


@pytest.mark.asyncio
async def test_transfer_updates_both_accounts_and_creates_balanced_entries(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    source_account_id = await create_account(client, headers)
    destination_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": source_account_id,
            "amount": "1500.00",
        },
    )
    assert deposit_response.status_code == 201

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers={
            **headers,
            "Idempotency-Key": "transfer-test-001",
        },
        json={
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "amount": "500.00",
            "description": "Account transfer",
        },
    )

    assert response.status_code == 201, response.text

    transaction = response.json()
    assert transaction["transaction_type"] == "transfer"
    assert transaction["status"] == "posted"

    source_account = await get_account(db_session, source_account_id)
    destination_account = await get_account(
        db_session,
        destination_account_id,
    )

    assert source_account.balance == Decimal("1000.00")
    assert destination_account.balance == Decimal("500.00")

    entries = await get_transaction_entries(
        db_session,
        transaction["id"],
    )
    assert_balanced_entries(entries)

    assert any(
        entry.entry_type == "debit" and entry.amount == Decimal("500.00")
        for entry in entries
    )
    assert any(
        entry.entry_type == "credit" and entry.amount == Decimal("500.00")
        for entry in entries
    )


@pytest.mark.asyncio
async def test_withdrawal_rejects_insufficient_funds_without_creating_transaction(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers={
            **headers,
            "Idempotency-Key": "insufficient-funds-001",
        },
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )

    assert response.status_code == 409

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("0.00")

    result = await db_session.execute(
        select(JournalTransaction).where(
            JournalTransaction.idempotency_key == "insufficient-funds-001"
        )
    )
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_user_cannot_deposit_into_another_users_account(
    client: AsyncClient,
    db_session,
):
    _, owner_headers = await create_authenticated_user(db_session)
    _, another_user_headers = await create_authenticated_user(db_session)

    account_id = await create_account(client, owner_headers)

    response = await client.post(
        "/api/v1/transactions/deposit",
        headers={
            **another_user_headers,
            "Idempotency-Key": "foreign-account-deposit-001",
        },
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )

    assert response.status_code == 404

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("0.00")


@pytest.mark.asyncio
async def test_repeated_idempotency_key_does_not_duplicate_deposit(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    request_headers = {
        **headers,
        "Idempotency-Key": "deposit-retry-001",
    }
    payload = {
        "account_id": account_id,
        "amount": "250.00",
        "description": "Retry test deposit",
    }

    first_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers,
        json=payload,
    )
    second_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers,
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    first_transaction = first_response.json()
    second_transaction = second_response.json()

    assert first_transaction["id"] == second_transaction["id"]

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("250.00")

    result = await db_session.execute(
        select(func.count())
        .select_from(JournalTransaction)
        .where(JournalTransaction.idempotency_key == "deposit-retry-001")
    )
    assert result.scalar_one() == 1


@pytest.mark.asyncio
async def test_deposit_reversal_posts_opposite_entries_and_preserves_original(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "400.00"},
    )
    assert deposit_response.status_code == 201
    original_id = deposit_response.json()["id"]
    original_entries = await get_transaction_entries(db_session, original_id)

    reversal_response = await client.post(
        f"/api/v1/transactions/{original_id}/reverse",
        headers={**headers, "Idempotency-Key": "reverse-deposit-001"},
    )

    assert reversal_response.status_code == 201, reversal_response.text
    reversal_data = reversal_response.json()
    assert reversal_data["transaction_type"] == "reversal"
    assert reversal_data["reversal_of_id"] == original_id
    reversal_entries = await get_transaction_entries(
        db_session,
        reversal_data["id"],
    )
    assert {
        (entry.ledger_account_id, entry.entry_type, entry.amount)
        for entry in reversal_entries
    } == {
        (
            entry.ledger_account_id,
            "credit" if entry.entry_type == "debit" else "debit",
            entry.amount,
        )
        for entry in original_entries
    }
    assert_balanced_entries(reversal_entries)
    assert (await get_account(db_session, account_id)).balance == Decimal("0.00")
    assert len(await get_transaction_entries(db_session, original_id)) == 2

    detail_response = await client.get(
        f"/api/v1/transactions/{original_id}",
        headers=headers,
    )
    assert detail_response.status_code == 200
    assert detail_response.json()["can_reverse"] is False
    assert detail_response.json()["reversed_by_reference"] == reversal_data["reference"]
    reversal_detail = await client.get(
        f"/api/v1/transactions/{reversal_data['id']}",
        headers=headers,
    )
    assert reversal_detail.status_code == 200
    assert (
        reversal_detail.json()["reversal_of_reference"]
        == deposit_response.json()["reference"]
    )
    reversal_history = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={"transaction_type": "reversal"},
    )
    assert reversal_history.status_code == 200
    assert [item["id"] for item in reversal_history.json()["items"]] == [
        reversal_data["id"]
    ]
    summary = await client.get(
        "/api/v1/transactions/summary",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["total_transactions"] == 2
    assert Decimal(summary.json()["total_reversals"]) == Decimal("400.00")


@pytest.mark.asyncio
async def test_withdrawal_reversal_restores_customer_balance(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "500.00"},
    )
    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": account_id, "amount": "125.00"},
    )
    assert deposit_response.status_code == 201
    assert withdrawal_response.status_code == 201

    reversal_response = await client.post(
        f"/api/v1/transactions/{withdrawal_response.json()['id']}/reverse",
        headers=headers,
    )

    assert reversal_response.status_code == 201, reversal_response.text
    assert (await get_account(db_session, account_id)).balance == Decimal("500.00")


@pytest.mark.asyncio
async def test_transfer_reversal_restores_both_parties_balances(
    client: AsyncClient,
    db_session,
):
    _, sender_headers = await create_authenticated_user(db_session)
    _, recipient_headers = await create_authenticated_user(db_session)
    source_id = await create_account(client, sender_headers)
    destination_id = await create_account(client, recipient_headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=sender_headers,
        json={"account_id": source_id, "amount": "300.00"},
    )
    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=sender_headers,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": "100.00",
        },
    )
    assert deposit_response.status_code == 201
    assert transfer_response.status_code == 201

    reversal_response = await client.post(
        f"/api/v1/transactions/{transfer_response.json()['id']}/reverse",
        headers=sender_headers,
    )

    assert reversal_response.status_code == 201, reversal_response.text
    assert (await get_account(db_session, source_id)).balance == Decimal("300.00")
    assert (await get_account(db_session, destination_id)).balance == Decimal("0.00")
    recipient_detail = await client.get(
        f"/api/v1/transactions/{reversal_response.json()['id']}",
        headers=recipient_headers,
    )
    assert recipient_detail.status_code == 200
    assert recipient_detail.json()["can_reverse"] is False


@pytest.mark.asyncio
async def test_reversal_rejects_overdraft_without_partial_writes(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "500.00"},
    )
    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": account_id, "amount": "450.00"},
    )
    assert deposit_response.status_code == 201
    assert withdrawal_response.status_code == 201

    response = await client.post(
        f"/api/v1/transactions/{deposit_response.json()['id']}/reverse",
        headers=headers,
    )

    assert response.status_code == 409
    assert "overdraw" in response.json()["detail"].lower()
    assert (await get_account(db_session, account_id)).balance == Decimal("50.00")
    result = await db_session.execute(
        select(func.count())
        .select_from(JournalTransaction)
        .where(JournalTransaction.transaction_type == "reversal")
    )
    assert result.scalar_one() == 0


@pytest.mark.asyncio
async def test_reversal_is_idempotent_and_original_can_only_be_reversed_once(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "200.00"},
    )
    assert deposit_response.status_code == 201
    transaction_id = deposit_response.json()["id"]

    request_headers = {
        **headers,
        "Idempotency-Key": "reverse-idempotent-001",
    }
    first = await client.post(
        f"/api/v1/transactions/{transaction_id}/reverse",
        headers=request_headers,
    )
    retry = await client.post(
        f"/api/v1/transactions/{transaction_id}/reverse",
        headers=request_headers,
    )
    different_key = await client.post(
        f"/api/v1/transactions/{transaction_id}/reverse",
        headers={**headers, "Idempotency-Key": "reverse-idempotent-002"},
    )

    assert first.status_code == 201, first.text
    assert retry.status_code == 201, retry.text
    assert retry.json()["id"] == first.json()["id"]
    assert different_key.status_code == 409
    result = await db_session.execute(
        select(func.count())
        .select_from(JournalTransaction)
        .where(JournalTransaction.reversal_of_id == transaction_id)
    )
    assert result.scalar_one() == 1


@pytest.mark.asyncio
async def test_only_original_creator_can_reverse_transaction(
    client: AsyncClient,
    db_session,
):
    _, owner_headers = await create_authenticated_user(db_session)
    _, another_user_headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, owner_headers)
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=owner_headers,
        json={"account_id": account_id, "amount": "200.00"},
    )
    assert deposit_response.status_code == 201

    response = await client.post(
        f"/api/v1/transactions/{deposit_response.json()['id']}/reverse",
        headers=another_user_headers,
    )

    assert response.status_code == 404
    assert (await get_account(db_session, account_id)).balance == Decimal("200.00")


@pytest.mark.asyncio
async def test_concurrent_reversals_create_one_posting(
    concurrent_client: AsyncClient,
    concurrent_session_factory,
):
    async with concurrent_session_factory() as session:
        user, headers = await create_authenticated_user(session)
        await session.commit()

    account_id = await create_account(concurrent_client, headers)
    deposit_response = await concurrent_client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "250.00"},
    )
    assert deposit_response.status_code == 201
    transaction_id = deposit_response.json()["id"]

    async def reverse(key: str):
        return await concurrent_client.post(
            f"/api/v1/transactions/{transaction_id}/reverse",
            headers={**headers, "Idempotency-Key": key},
        )

    first, second = await asyncio.gather(
        reverse("concurrent-reversal-001"),
        reverse("concurrent-reversal-002"),
    )

    assert sorted([first.status_code, second.status_code]) == [201, 409]
    async with concurrent_session_factory() as session:
        account = await session.get(Account, uuid.UUID(account_id))
        assert account is not None
        assert account.balance == Decimal("0.00")

        result = await session.execute(
            select(func.count())
            .select_from(JournalTransaction)
            .where(
                JournalTransaction.created_by == user.id,
                JournalTransaction.transaction_type == "reversal",
            )
        )
        assert result.scalar_one() == 1


@pytest.mark.asyncio
async def test_repeated_idempotency_key_does_not_duplicate_withdrawal(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "1000.00"},
    )
    assert deposit_response.status_code == 201

    request_headers = {
        **headers,
        "Idempotency-Key": "withdrawal-retry-001",
    }
    payload = {"account_id": account_id, "amount": "400.00"}

    first_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=request_headers,
        json=payload,
    )
    second_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=request_headers,
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["id"] == second_response.json()["id"]

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("600.00")


@pytest.mark.asyncio
async def test_repeated_idempotency_key_does_not_duplicate_transfer(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    source_account_id = await create_account(client, headers)
    destination_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_account_id, "amount": "1000.00"},
    )
    assert deposit_response.status_code == 201

    request_headers = {
        **headers,
        "Idempotency-Key": "transfer-retry-001",
    }
    payload = {
        "source_account_id": source_account_id,
        "destination_account_id": destination_account_id,
        "amount": "300.00",
    }

    first_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=request_headers,
        json=payload,
    )
    second_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=request_headers,
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["id"] == second_response.json()["id"]

    source = await get_account(db_session, source_account_id)
    destination = await get_account(db_session, destination_account_id)
    assert source.balance == Decimal("700.00")
    assert destination.balance == Decimal("300.00")


@pytest.mark.asyncio
async def test_reusing_idempotency_key_with_different_payload_returns_conflict(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    request_headers = {
        **headers,
        "Idempotency-Key": "deposit-conflict-001",
    }

    first_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers,
        json={
            "account_id": account_id,
            "amount": "250.00",
        },
    )

    second_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("250.00")


@pytest.mark.asyncio
async def test_transaction_history_returns_only_current_users_transactions(
    client: AsyncClient,
    db_session,
):
    _, user_headers = await create_authenticated_user(db_session)
    _, another_user_headers = await create_authenticated_user(db_session)

    user_account_id = await create_account(client, user_headers)
    another_account_id = await create_account(client, another_user_headers)

    own_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=user_headers,
        json={
            "account_id": user_account_id,
            "amount": "500.00",
            "description": "My deposit",
        },
    )
    foreign_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=another_user_headers,
        json={
            "account_id": another_account_id,
            "amount": "900.00",
            "description": "Other user's deposit",
        },
    )

    assert own_deposit.status_code == 201
    assert foreign_deposit.status_code == 201

    response = await client.get(
        "/api/v1/transactions/history",
        headers=user_headers,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == own_deposit.json()["id"]


@pytest.mark.asyncio
async def test_transaction_history_filters_by_account_and_type(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    first_account_id = await create_account(client, headers)
    second_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": first_account_id,
            "amount": "1000.00",
            "description": "First account deposit",
        },
    )
    assert deposit_response.status_code == 201

    second_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": second_account_id,
            "amount": "700.00",
            "description": "Second account deposit",
        },
    )
    assert second_deposit.status_code == 201

    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={
            "account_id": first_account_id,
            "amount": "200.00",
            "description": "First account withdrawal",
        },
    )
    assert withdrawal_response.status_code == 201

    response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={
            "account_id": first_account_id,
            "transaction_type": "deposit",
        },
    )

    assert response.status_code == 200

    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == deposit_response.json()["id"]
    assert data["items"][0]["transaction_type"] == "deposit"


@pytest.mark.asyncio
async def test_transaction_history_supports_search_amount_and_pagination(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    first_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "100.00",
            "description": "Small deposit",
        },
    )
    second_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
            "description": "Large deposit",
        },
    )
    third_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "900.00",
            "description": "Another deposit",
        },
    )

    assert first_deposit.status_code == 201
    assert second_deposit.status_code == 201
    assert third_deposit.status_code == 201

    search_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={"search": "Large deposit"},
    )

    assert search_response.status_code == 200
    assert search_response.json()["total"] == 1
    assert search_response.json()["items"][0]["id"] == second_deposit.json()["id"]

    amount_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={
            "min_amount": "400.00",
            "max_amount": "600.00",
        },
    )

    assert amount_response.status_code == 200
    assert amount_response.json()["total"] == 1
    assert Decimal(amount_response.json()["items"][0]["amount"]) == Decimal("500.00")

    pagination_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={
            "page": 1,
            "page_size": 2,
            "sort_by": "amount",
            "sort_order": "asc",
        },
    )

    assert pagination_response.status_code == 200

    pagination_data = pagination_response.json()
    assert pagination_data["total"] == 3
    assert pagination_data["page"] == 1
    assert pagination_data["page_size"] == 2
    assert pagination_data["total_pages"] == 2
    assert len(pagination_data["items"]) == 2


@pytest.mark.asyncio
async def test_transaction_summary_returns_correct_totals(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    first_account_id = await create_account(client, headers)
    second_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": first_account_id,
            "amount": "1000.00",
        },
    )
    assert deposit_response.status_code == 201

    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={
            "account_id": first_account_id,
            "amount": "200.00",
        },
    )
    assert withdrawal_response.status_code == 201

    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": first_account_id,
            "destination_account_id": second_account_id,
            "amount": "300.00",
        },
    )
    assert transfer_response.status_code == 201

    response = await client.get(
        "/api/v1/transactions/summary",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["total_transactions"] == 3
    assert Decimal(data["total_deposits"]) == Decimal("1000.00")
    assert Decimal(data["total_withdrawals"]) == Decimal("200.00")
    assert Decimal(data["total_transfers"]) == Decimal("300.00")


@pytest.mark.asyncio
async def test_transaction_detail_returns_transaction_and_entries(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "750.00",
            "description": "Detail test deposit",
        },
    )
    assert deposit_response.status_code == 201

    transaction_id = deposit_response.json()["id"]

    response = await client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=headers,
    )

    assert response.status_code == 200

    data = response.json()
    assert data["id"] == transaction_id
    assert data["transaction_type"] == "deposit"
    assert Decimal(data["amount"]) == Decimal("750.00")
    assert len(data["entries"]) == 1
    assert data["entries"][0]["account_id"] == account_id


@pytest.mark.asyncio
async def test_transaction_detail_shows_withdrawal_and_transfer_entries(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    source_account_id = await create_account(client, headers)
    destination_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_account_id, "amount": "1000.00"},
    )
    assert deposit_response.status_code == 201

    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": source_account_id, "amount": "150.00"},
    )
    assert withdrawal_response.status_code == 201

    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "amount": "250.00",
        },
    )
    assert transfer_response.status_code == 201

    withdrawal_detail = await client.get(
        f"/api/v1/transactions/{withdrawal_response.json()['id']}",
        headers=headers,
    )
    assert withdrawal_detail.status_code == 200
    withdrawal_data = withdrawal_detail.json()
    assert Decimal(withdrawal_data["amount"]) == Decimal("150.00")
    assert len(withdrawal_data["entries"]) == 1
    assert withdrawal_data["entries"][0]["account_id"] == source_account_id
    assert withdrawal_data["entries"][0]["entry_type"] == "debit"

    transfer_detail = await client.get(
        f"/api/v1/transactions/{transfer_response.json()['id']}",
        headers=headers,
    )
    assert transfer_detail.status_code == 200
    transfer_data = transfer_detail.json()
    assert Decimal(transfer_data["amount"]) == Decimal("250.00")
    assert {
        entry["account_id"]: entry["entry_type"] for entry in transfer_data["entries"]
    } == {
        source_account_id: "debit",
        destination_account_id: "credit",
    }


@pytest.mark.asyncio
async def test_user_cannot_view_another_users_transaction_detail(
    client: AsyncClient,
    db_session,
):
    _, owner_headers = await create_authenticated_user(db_session)
    _, another_user_headers = await create_authenticated_user(db_session)

    account_id = await create_account(client, owner_headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=owner_headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )
    assert deposit_response.status_code == 201

    transaction_id = deposit_response.json()["id"]

    response = await client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=another_user_headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_transaction_history_rejects_invalid_amount_range(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={
            "min_amount": "500.00",
            "max_amount": "100.00",
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_same_user_transfer_appears_once_in_history(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)

    source_account_id = await create_account(client, headers)
    destination_account_id = await create_account(client, headers)

    # Fund the source account.
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": source_account_id,
            "amount": "1000.00",
        },
    )
    assert deposit_response.status_code == 201

    # Transfer between two accounts owned by the same user.
    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "amount": "300.00",
        },
    )
    assert transfer_response.status_code == 201

    # Fetch the user's complete transaction history.
    history_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
    )

    assert history_response.status_code == 200

    history = history_response.json()
    transactions = history["items"]

    # One deposit + one transfer. Transfer must not appear twice.
    assert history["total"] == 2

    transfer_transactions = [
        transaction
        for transaction in transactions
        if transaction["transaction_type"] == "transfer"
    ]

    assert len(transfer_transactions) == 1


@pytest.mark.asyncio
async def test_transfer_between_different_users_is_visible_to_both(
    client: AsyncClient,
    db_session,
):
    _user_a, headers_a = await create_authenticated_user(db_session)
    _user_b, headers_b = await create_authenticated_user(db_session)

    source_account_id = await create_account(client, headers_a)
    destination_account_id = await create_account(client, headers_b)

    # Fund User A's account.
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers_a,
        json={
            "account_id": source_account_id,
            "amount": "1000.00",
        },
    )
    assert deposit_response.status_code == 201

    # User A transfers money to User B.
    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers_a,
        json={
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "amount": "300.00",
        },
    )
    assert transfer_response.status_code == 201

    transaction_id = transfer_response.json()["id"]

    # Both users should see the transfer in history.
    history_a = await client.get(
        "/api/v1/transactions/history",
        headers=headers_a,
    )
    history_b = await client.get(
        "/api/v1/transactions/history",
        headers=headers_b,
    )

    assert history_a.status_code == 200
    assert history_b.status_code == 200

    assert history_a.json()["total"] == 2  # Deposit + transfer
    assert history_b.json()["total"] == 1  # Transfer only

    # Both users can access the transaction detail.
    detail_a = await client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=headers_a,
    )
    detail_b = await client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=headers_b,
    )

    assert detail_a.status_code == 200
    assert detail_b.status_code == 200

    # Each user sees only their own account entry.
    entries_a = detail_a.json()["entries"]
    entries_b = detail_b.json()["entries"]

    assert len(entries_a) == 1
    assert len(entries_b) == 1

    assert entries_a[0]["account_id"] == source_account_id
    assert entries_b[0]["account_id"] == destination_account_id


@pytest.mark.asyncio
async def test_deposit_into_closed_account_is_rejected(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    # Close the account (its initial balance is zero).
    close_response = await client.patch(
        f"/api/v1/accounts/{account_id}/close",
        headers=headers,
        json={"reason": "Closing for a ledger test"},
    )
    assert close_response.status_code == 200

    # Attempt to deposit into the closed account.
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )

    assert deposit_response.status_code == 409

    # Verify no transaction was created.
    history_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
    )
    assert history_response.status_code == 200
    assert history_response.json()["total"] == 0


@pytest.mark.asyncio
async def test_withdrawal_from_closed_account_is_rejected(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    # Fund the account.
    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )
    assert deposit_response.status_code == 201

    # Withdraw the full balance so the account can be closed.
    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "500.00",
        },
    )
    assert withdrawal_response.status_code == 201

    # Close the zero-balance account.
    close_response = await client.patch(
        f"/api/v1/accounts/{account_id}/close",
        headers=headers,
        json={"reason": "Closing for a ledger test"},
    )
    assert close_response.status_code == 200

    # Attempt another withdrawal.
    rejected_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={
            "account_id": account_id,
            "amount": "100.00",
        },
    )

    assert rejected_response.status_code == 409

    # Failed withdrawal must not create another transaction.
    history_response = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
    )
    assert history_response.status_code == 200
    assert history_response.json()["total"] == 2


@pytest.mark.asyncio
async def test_transfer_to_closed_account_is_rejected(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)

    source_account_id = await create_account(client, headers)
    destination_account_id = await create_account(client, headers)

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={
            "account_id": source_account_id,
            "amount": "1000.00",
        },
    )
    assert deposit_response.status_code == 201

    close_response = await client.patch(
        f"/api/v1/accounts/{destination_account_id}/close",
        headers=headers,
        json={"reason": "Closing for a ledger test"},
    )
    assert close_response.status_code == 200

    transfer_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_account_id,
            "destination_account_id": destination_account_id,
            "amount": "300.00",
        },
    )

    assert transfer_response.status_code == 409

    source = await get_account(db_session, source_account_id)
    destination = await get_account(db_session, destination_account_id)

    assert source.balance == Decimal("1000.00")
    assert destination.balance == Decimal("0.00")


@pytest.mark.asyncio
async def test_transfer_between_same_account_is_rejected(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "1000.00"},
    )

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": account_id,
            "destination_account_id": account_id,
            "amount": "300.00",
        },
    )

    assert response.status_code == 400

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("1000.00")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount",
    ["0", "-100", "0.001", "10000000000000.00"],
)
async def test_invalid_deposit_amounts_are_rejected(
    client: AsyncClient,
    db_session,
    amount: str,
):
    _user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    response = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": amount},
    )

    assert response.status_code == 422

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("0.00")


@pytest.mark.asyncio
async def test_transaction_endpoint_requires_authentication(
    client: AsyncClient,
):
    response = await client.get("/api/v1/transactions/history")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_transfer_with_insufficient_funds_changes_nothing(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)

    source_id = await create_account(client, headers)
    destination_id = await create_account(client, headers)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "200.00"},
    )

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": "500.00",
        },
    )

    assert response.status_code == 409

    source = await get_account(db_session, source_id)
    destination = await get_account(db_session, destination_id)

    assert source.balance == Decimal("200.00")
    assert destination.balance == Decimal("0.00")

    history = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
    )

    # Only the original deposit should exist.
    assert history.json()["total"] == 1


@pytest.mark.asyncio
async def test_cross_user_transfer_requires_sender_to_own_source_account(
    client: AsyncClient,
    db_session,
):
    _, headers_a = await create_authenticated_user(db_session)
    _, headers_b = await create_authenticated_user(db_session)

    source_id = await create_account(client, headers_a)
    destination_id = await create_account(client, headers_b)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers_a,
        json={"account_id": source_id, "amount": "1000.00"},
    )

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers_a,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": "300.00",
        },
    )

    assert response.status_code == 201, response.text

    source = await get_account(db_session, source_id)
    destination = await get_account(db_session, destination_id)

    assert source.balance == Decimal("700.00")
    assert destination.balance == Decimal("300.00")

    unauthorized_source_response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers_a,
        json={
            "source_account_id": destination_id,
            "destination_account_id": source_id,
            "amount": "100.00",
        },
    )
    assert unauthorized_source_response.status_code == 404

    source_after_rejected_transfer = await get_account(db_session, source_id)
    destination_after_rejected_transfer = await get_account(db_session, destination_id)
    assert source_after_rejected_transfer.balance == Decimal("700.00")
    assert destination_after_rejected_transfer.balance == Decimal("300.00")

    history_a = await client.get(
        "/api/v1/transactions/history",
        headers=headers_a,
    )
    history_b = await client.get(
        "/api/v1/transactions/history",
        headers=headers_b,
    )

    assert history_a.json()["total"] == 2
    assert history_b.json()["total"] == 1


@pytest.mark.asyncio
async def test_transfer_from_closed_account_is_rejected(
    client: AsyncClient,
    db_session,
):
    _user, headers = await create_authenticated_user(db_session)

    source_id = await create_account(client, headers)
    destination_id = await create_account(client, headers)

    close_response = await client.patch(
        f"/api/v1/accounts/{source_id}/close",
        headers=headers,
        json={"reason": "Closing for a ledger test"},
    )
    assert close_response.status_code == 200

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": "100.00",
        },
    )

    assert response.status_code == 409

    source = await get_account(db_session, source_id)
    destination = await get_account(db_session, destination_id)

    assert source.balance == Decimal("0.00")
    assert destination.balance == Decimal("0.00")

    history = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
    )
    assert history.json()["total"] == 0


# ============================================================
# ADDITIONAL FEATURE-4 EDGE CASE TESTS
# ============================================================


# 1. Invalid withdrawal amounts
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount",
    ["0", "-100", "0.001", "10000000000000.00"],
)
async def test_invalid_withdrawal_amounts_are_rejected(
    client: AsyncClient,
    db_session,
    amount: str,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": account_id, "amount": amount},
    )

    assert response.status_code == 422

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("0.00")


# 2. Invalid transfer amounts
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount",
    ["0", "-100", "0.001", "10000000000000.00"],
)
async def test_invalid_transfer_amounts_are_rejected(
    client: AsyncClient,
    db_session,
    amount: str,
):
    _, headers = await create_authenticated_user(db_session)

    source_id = await create_account(client, headers)
    destination_id = await create_account(client, headers)

    response = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": amount,
        },
    )

    assert response.status_code == 422

    source = await get_account(db_session, source_id)
    destination = await get_account(db_session, destination_id)

    assert source.balance == Decimal("0.00")
    assert destination.balance == Decimal("0.00")


# 3. All transaction endpoints require authentication
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        (
            "POST",
            "/api/v1/transactions/deposit",
            {"account_id": str(uuid.uuid4()), "amount": "100.00"},
        ),
        (
            "POST",
            "/api/v1/transactions/withdrawal",
            {"account_id": str(uuid.uuid4()), "amount": "100.00"},
        ),
        (
            "POST",
            "/api/v1/transactions/transfer",
            {
                "source_account_id": str(uuid.uuid4()),
                "destination_account_id": str(uuid.uuid4()),
                "amount": "100.00",
            },
        ),
        ("GET", "/api/v1/transactions/history", None),
        ("GET", "/api/v1/transactions/summary", None),
        ("GET", f"/api/v1/transactions/{uuid.uuid4()}", None),
    ],
)
async def test_all_transaction_endpoints_require_authentication(
    client: AsyncClient,
    method: str,
    path: str,
    payload: dict | None,
):
    response = await client.request(
        method,
        path,
        json=payload,
    )

    assert response.status_code == 401


# 4. User cannot filter history using another user's account
@pytest.mark.asyncio
async def test_history_does_not_expose_foreign_account_transactions(
    client: AsyncClient,
    db_session,
):
    _, headers_a = await create_authenticated_user(db_session)
    _, headers_b = await create_authenticated_user(db_session)

    await create_account(client, headers_a)
    account_b = await create_account(client, headers_b)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers_b,
        json={"account_id": account_b, "amount": "500.00"},
    )

    response = await client.get(
        "/api/v1/transactions/history",
        headers=headers_a,
        params={"account_id": account_b},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


# 5. Summary respects account filtering
@pytest.mark.asyncio
async def test_transaction_summary_filters_by_account(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    account_a = await create_account(client, headers)
    account_b = await create_account(client, headers)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_a, "amount": "1000.00"},
    )

    await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": account_a, "amount": "200.00"},
    )

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_b, "amount": "500.00"},
    )

    response = await client.get(
        "/api/v1/transactions/summary",
        headers=headers,
        params={"account_id": account_a},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_transactions"] == 2
    assert Decimal(data["total_deposits"]) == Decimal("1000.00")
    assert Decimal(data["total_withdrawals"]) == Decimal("200.00")
    assert Decimal(data["total_transfers"]) == Decimal("0.00")


# 6. Idempotency keys are scoped to individual users
@pytest.mark.asyncio
async def test_idempotency_key_is_scoped_to_user(
    client: AsyncClient,
    db_session,
):
    _, headers_a = await create_authenticated_user(db_session)
    _, headers_b = await create_authenticated_user(db_session)

    account_a = await create_account(client, headers_a)
    account_b = await create_account(client, headers_b)

    request_headers_a = {
        **headers_a,
        "Idempotency-Key": "shared-user-key-001",
    }

    request_headers_b = {
        **headers_b,
        "Idempotency-Key": "shared-user-key-001",
    }

    response_a = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers_a,
        json={"account_id": account_a, "amount": "300.00"},
    )

    response_b = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers_b,
        json={"account_id": account_b, "amount": "300.00"},
    )

    assert response_a.status_code == 201
    assert response_b.status_code == 201

    assert response_a.json()["id"] != response_b.json()["id"]

    account_a_data = await get_account(db_session, account_a)
    account_b_data = await get_account(db_session, account_b)

    assert account_a_data.balance == Decimal("300.00")
    assert account_b_data.balance == Decimal("300.00")


# 7. Idempotency key cannot be reused for another operation
@pytest.mark.asyncio
async def test_idempotency_key_reuse_across_operations_returns_conflict(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "1000.00"},
    )

    request_headers = {
        **headers,
        "Idempotency-Key": "cross-operation-key-001",
    }

    deposit_response = await client.post(
        "/api/v1/transactions/deposit",
        headers=request_headers,
        json={"account_id": account_id, "amount": "200.00"},
    )

    withdrawal_response = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=request_headers,
        json={"account_id": account_id, "amount": "200.00"},
    )

    assert deposit_response.status_code == 201
    assert withdrawal_response.status_code == 409

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("1200.00")


# 8. Nonexistent transaction detail returns 404
@pytest.mark.asyncio
async def test_nonexistent_transaction_detail_returns_404(
    client: AsyncClient,
    db_session,
):
    _, headers = await create_authenticated_user(db_session)

    response = await client.get(
        f"/api/v1/transactions/{uuid.uuid4()}",
        headers=headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_deposit_rolls_back_when_posting_fails(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    async def fail_posting(session, transaction_id):
        raise RuntimeError("Simulated ledger posting failure")

    monkeypatch.setattr(
        LedgerService,
        "_validate_balance",
        staticmethod(fail_posting),
    )

    with pytest.raises(RuntimeError, match="Simulated ledger posting failure"):
        await LedgerService.deposit(
            db_session,
            user_id=user.id,
            account_id=uuid.UUID(account_id),
            amount=Decimal("500.00"),
        )

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("0.00")

    result = await db_session.execute(
        select(func.count()).select_from(JournalTransaction)
    )
    assert result.scalar_one() == 0

    result = await db_session.execute(select(func.count()).select_from(LedgerEntry))
    assert result.scalar_one() == 0


@pytest.mark.asyncio
async def test_withdrawal_rolls_back_when_posting_fails(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    user, headers = await create_authenticated_user(db_session)
    account_id = await create_account(client, headers)

    deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "1000.00"},
    )
    assert deposit.status_code == 201

    async def fail_posting(session, transaction_id):
        raise RuntimeError("Simulated ledger posting failure")

    monkeypatch.setattr(
        LedgerService,
        "_validate_balance",
        staticmethod(fail_posting),
    )

    with pytest.raises(RuntimeError, match="Simulated ledger posting failure"):
        await LedgerService.withdrawal(
            db_session,
            user_id=user.id,
            account_id=uuid.UUID(account_id),
            amount=Decimal("400.00"),
        )

    account = await get_account(db_session, account_id)
    assert account.balance == Decimal("1000.00")

    result = await db_session.execute(
        select(func.count())
        .select_from(JournalTransaction)
        .where(JournalTransaction.transaction_type == "withdrawal")
    )
    assert result.scalar_one() == 0


@pytest.mark.asyncio
async def test_concurrent_withdrawals_prevent_negative_balance(
    concurrent_client: AsyncClient,
    concurrent_session_factory,
):
    async with concurrent_session_factory() as session:
        _user, headers = await create_authenticated_user(session)
        await session.commit()

    account_id = await create_account(concurrent_client, headers)

    deposit = await concurrent_client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": account_id, "amount": "1000.00"},
    )
    assert deposit.status_code == 201

    async def withdraw(key: str):
        return await concurrent_client.post(
            "/api/v1/transactions/withdrawal",
            headers={
                **headers,
                "Idempotency-Key": key,
            },
            json={
                "account_id": account_id,
                "amount": "700.00",
            },
        )

    first, second = await asyncio.gather(
        withdraw("concurrent-withdrawal-001"),
        withdraw("concurrent-withdrawal-002"),
    )

    assert sorted([first.status_code, second.status_code]) == [201, 409]

    async with concurrent_session_factory() as session:
        account = await session.get(Account, uuid.UUID(account_id))
        assert account is not None
        assert account.balance == Decimal("300.00")

        result = await session.execute(
            select(func.count())
            .select_from(JournalTransaction)
            .where(JournalTransaction.transaction_type == "withdrawal")
        )
        assert result.scalar_one() == 1


@pytest.mark.asyncio
async def test_concurrent_identical_deposits_are_idempotent(
    concurrent_client: AsyncClient,
    concurrent_session_factory,
):
    async with concurrent_session_factory() as session:
        user, headers = await create_authenticated_user(session)
        await session.commit()

    account_id = await create_account(concurrent_client, headers)

    request_headers = {
        **headers,
        "Idempotency-Key": "concurrent-deposit-001",
    }
    payload = {
        "account_id": account_id,
        "amount": "500.00",
    }

    async def deposit():
        return await concurrent_client.post(
            "/api/v1/transactions/deposit",
            headers=request_headers,
            json=payload,
        )

    first, second = await asyncio.gather(deposit(), deposit())

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    assert first.json()["id"] == second.json()["id"]

    async with concurrent_session_factory() as session:
        account = await session.get(Account, uuid.UUID(account_id))
        assert account is not None
        assert account.balance == Decimal("500.00")

        result = await session.execute(
            select(func.count())
            .select_from(JournalTransaction)
            .where(
                JournalTransaction.created_by == user.id,
                JournalTransaction.idempotency_key == "concurrent-deposit-001",
            )
        )
        assert result.scalar_one() == 1
