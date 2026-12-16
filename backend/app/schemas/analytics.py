from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class AnalyticsTotals(BaseModel):
    currency: str
    transaction_count: int
    money_in: Decimal
    money_out: Decimal
    net_movement: Decimal
    transfer_volume: Decimal
    transfer_in: Decimal | None
    transfer_out: Decimal | None


class AnalyticsChanges(BaseModel):
    money_in: Decimal
    money_in_percent: Decimal | None
    money_out: Decimal
    money_out_percent: Decimal | None
    net_movement: Decimal
    net_movement_percent: Decimal | None
    transfer_volume: Decimal
    transfer_volume_percent: Decimal | None


class AnalyticsSummary(BaseModel):
    currency: str
    current: AnalyticsTotals
    previous: AnalyticsTotals
    change: AnalyticsChanges


class AnalyticsTrendPoint(BaseModel):
    bucket_start: date
    currency: str
    money_in: Decimal
    money_out: Decimal
    net_movement: Decimal
    transfer_volume: Decimal
    transfer_in: Decimal | None
    transfer_out: Decimal | None


class AnalyticsTypeDistribution(BaseModel):
    transaction_type: Literal["deposit", "withdrawal", "transfer", "reversal"]
    currency: str
    transaction_count: int
    total_amount: Decimal


class AnalyticsLargestTransaction(BaseModel):
    id: UUID
    reference: str
    transaction_type: Literal["deposit", "withdrawal", "transfer", "reversal"]
    amount: Decimal
    currency: str
    description: str | None
    created_at: datetime
    reversal_of_id: UUID | None


class AnalyticsResponse(BaseModel):
    date_from: date
    date_to: date
    previous_date_from: date
    previous_date_to: date
    timezone: str
    interval: Literal["week", "month"]
    account_id: UUID | None
    summary: list[AnalyticsSummary]
    trends: list[AnalyticsTrendPoint]
    type_distribution: list[AnalyticsTypeDistribution]
    largest_transactions: list[AnalyticsLargestTransaction]
