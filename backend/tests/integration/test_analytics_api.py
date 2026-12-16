import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.journal_transaction import JournalTransaction
from app.models.user import User

TIMEZONE = ZoneInfo("Asia/Kolkata")


async def create_user(db_session, name: str) -> dict[str, str]:
    user = User(
        full_name=name,
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


async def create_account(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"account_type": "savings", "account_name": "Analytics test"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.asyncio
async def test_overview_excludes_transfers_and_counts_reversals_when_posted(
    client: AsyncClient,
    db_session,
):
    headers = await create_user(db_session, "Analytics Owner")
    source_id = await create_account(client, headers)
    destination_id = await create_account(client, headers)
    today = datetime.now(TIMEZONE).date()

    previous_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "200.00"},
    )
    current_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "500.00"},
    )
    boundary_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "20.00"},
    )
    next_day_deposit = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "25.00"},
    )
    withdrawal = await client.post(
        "/api/v1/transactions/withdrawal",
        headers=headers,
        json={"account_id": source_id, "amount": "100.00"},
    )
    transfer = await client.post(
        "/api/v1/transactions/transfer",
        headers=headers,
        json={
            "source_account_id": source_id,
            "destination_account_id": destination_id,
            "amount": "50.00",
        },
    )
    reversal = await client.post(
        f"/api/v1/transactions/{withdrawal.json()['id']}/reverse",
        headers={**headers, "Idempotency-Key": "analytics-reversal-001"},
    )
    transfer_reversal = await client.post(
        f"/api/v1/transactions/{transfer.json()['id']}/reverse",
        headers={**headers, "Idempotency-Key": "analytics-reversal-003"},
    )
    deposit_to_reverse = await client.post(
        "/api/v1/transactions/deposit",
        headers=headers,
        json={"account_id": source_id, "amount": "75.00"},
    )
    deposit_reversal = await client.post(
        f"/api/v1/transactions/{deposit_to_reverse.json()['id']}/reverse",
        headers={**headers, "Idempotency-Key": "analytics-reversal-002"},
    )
    assert all(
        response.status_code == 201
        for response in (
            previous_deposit,
            current_deposit,
            boundary_deposit,
            next_day_deposit,
            withdrawal,
            transfer,
            reversal,
            transfer_reversal,
            deposit_to_reverse,
            deposit_reversal,
        )
    )

    current_timestamp = datetime(
        today.year, today.month, today.day, 12, tzinfo=TIMEZONE
    )
    previous_timestamp = current_timestamp - timedelta(days=1)
    next_day_timestamp = current_timestamp.replace(
        hour=0, minute=0, second=0, microsecond=0
    ) + timedelta(days=1)
    current_midnight = current_timestamp.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    for transaction_id, created_at in (
        (previous_deposit.json()["id"], previous_timestamp),
        (current_deposit.json()["id"], current_timestamp),
        (boundary_deposit.json()["id"], current_midnight),
        (next_day_deposit.json()["id"], next_day_timestamp),
        (withdrawal.json()["id"], current_timestamp),
        (transfer.json()["id"], current_timestamp),
        (reversal.json()["id"], current_timestamp),
        (transfer_reversal.json()["id"], current_timestamp),
        (deposit_to_reverse.json()["id"], current_timestamp),
        (deposit_reversal.json()["id"], current_timestamp),
    ):
        await db_session.execute(
            update(JournalTransaction)
            .where(JournalTransaction.id == uuid.UUID(transaction_id))
            .values(created_at=created_at)
        )
    await db_session.commit()

    response = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params={
            "account_id": source_id,
            "date_from": today.isoformat(),
            "date_to": today.isoformat(),
            "interval": "week",
        },
    )

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    summary = result["summary"][0]
    assert summary["currency"] == "INR"
    assert summary["current"]["transaction_count"] == 8
    assert Decimal(summary["current"]["money_in"]) == Decimal("695.00")
    assert Decimal(summary["current"]["money_out"]) == Decimal("175.00")
    assert Decimal(summary["current"]["net_movement"]) == Decimal("520.00")
    assert Decimal(summary["current"]["transfer_volume"]) == Decimal("0.00")
    assert Decimal(summary["current"]["transfer_out"]) == Decimal("50.00")
    assert Decimal(summary["current"]["transfer_in"]) == Decimal("50.00")
    assert summary["previous"]["transaction_count"] == 1
    assert Decimal(summary["previous"]["money_in"]) == Decimal("200.00")
    assert Decimal(summary["change"]["money_in"]) == Decimal("495.00")
    assert Decimal(summary["change"]["money_in_percent"]) == Decimal("247.50")
    assert summary["change"]["money_out_percent"] is None
    assert len(result["trends"]) == 1
    assert result["trends"][0]["bucket_start"] <= today.isoformat()
    distribution = {
        item["transaction_type"]: item
        for item in result["type_distribution"]
    }
    assert distribution["deposit"]["transaction_count"] == 3
    assert Decimal(distribution["deposit"]["total_amount"]) == Decimal("595.00")
    assert distribution["reversal"]["transaction_count"] == 3
    assert len(result["largest_transactions"]) == 5
    assert Decimal(result["largest_transactions"][0]["amount"]) == Decimal("500.00")

    drilldown = await client.get(
        "/api/v1/transactions/history",
        headers=headers,
        params={
            "account_id": source_id,
            "date_from": f"{today.isoformat()}T00:00:00+05:30",
            "date_to": f"{today.isoformat()}T23:59:59.999999+05:30",
        },
    )
    assert drilldown.status_code == 200, drilldown.text
    assert drilldown.json()["total"] == 8

    user_wide_response = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params={
            "date_from": today.isoformat(),
            "date_to": today.isoformat(),
        },
    )
    assert user_wide_response.status_code == 200, user_wide_response.text
    user_wide_summary = user_wide_response.json()["summary"][0]["current"]
    assert Decimal(user_wide_summary["transfer_volume"]) == Decimal("0.00")
    assert user_wide_summary["transfer_in"] is None
    assert user_wide_summary["transfer_out"] is None

    destination_response = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params={
            "account_id": destination_id,
            "date_from": today.isoformat(),
            "date_to": today.isoformat(),
        },
    )
    assert destination_response.status_code == 200, destination_response.text
    destination_totals = destination_response.json()["summary"][0]["current"]
    assert destination_totals["transaction_count"] == 2
    assert Decimal(destination_totals["money_in"]) == Decimal("0.00")
    assert Decimal(destination_totals["money_out"]) == Decimal("0.00")
    assert Decimal(destination_totals["transfer_volume"]) == Decimal("0.00")
    assert Decimal(destination_totals["transfer_in"]) == Decimal("50.00")
    assert Decimal(destination_totals["transfer_out"]) == Decimal("50.00")


@pytest.mark.asyncio
async def test_overview_validates_date_pair_and_account_ownership(
    client: AsyncClient,
    db_session,
):
    owner_headers = await create_user(db_session, "Analytics Account Owner")
    other_headers = await create_user(db_session, "Analytics Other User")
    account_id = await create_account(client, owner_headers)

    partial_range = await client.get(
        "/api/v1/analytics/overview",
        headers=owner_headers,
        params={"date_from": "2025-01-01"},
    )
    assert partial_range.status_code == 400

    reversed_range = await client.get(
        "/api/v1/analytics/overview",
        headers=owner_headers,
        params={"date_from": "2025-02-01", "date_to": "2025-01-01"},
    )
    assert reversed_range.status_code == 400

    unowned_account = await client.get(
        "/api/v1/analytics/overview",
        headers=other_headers,
        params={"account_id": account_id},
    )
    assert unowned_account.status_code == 404

    unauthorized = await client.get("/api/v1/analytics/overview")
    assert unauthorized.status_code == 401


@pytest.mark.asyncio
async def test_empty_account_overview_returns_zero_month_bucket(
    client: AsyncClient,
    db_session,
):
    headers = await create_user(db_session, "Analytics Empty User")
    account_id = await create_account(client, headers)

    response = await client.get(
        "/api/v1/analytics/overview",
        headers=headers,
        params={
            "account_id": account_id,
            "date_from": "2025-02-14",
            "date_to": "2025-02-14",
            "interval": "month",
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    current = result["summary"][0]["current"]
    assert current["transaction_count"] == 0
    assert Decimal(current["money_in"]) == Decimal("0.00")
    assert Decimal(current["money_out"]) == Decimal("0.00")
    assert result["summary"][0]["change"]["money_in_percent"] is None
    assert result["trends"] == [
        {
            "bucket_start": "2025-02-01",
            "currency": "INR",
            "money_in": "0.00",
            "money_out": "0.00",
            "net_movement": "0.00",
            "transfer_volume": "0.00",
            "transfer_in": "0.00",
            "transfer_out": "0.00",
        }
    ]
    assert result["type_distribution"] == []
    assert result["largest_transactions"] == []
