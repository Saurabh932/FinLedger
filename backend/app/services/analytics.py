from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import AnalyticsCache
from app.repositories.analytics import AnalyticsRepository
from app.schemas.analytics import (
    AnalyticsChanges,
    AnalyticsLargestTransaction,
    AnalyticsResponse,
    AnalyticsSummary,
    AnalyticsTotals,
    AnalyticsTrendPoint,
    AnalyticsTypeDistribution,
)
from app.services.account import AccountService

ANALYTICS_TIMEZONE = ZoneInfo("Asia/Kolkata")
ZERO = Decimal("0.00")


def _decimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _percent_change(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous == ZERO:
        return None
    return ((current - previous) / abs(previous) * Decimal(100)).quantize(
        Decimal("0.01")
    )


def _empty_totals(currency: str, account_selected: bool) -> AnalyticsTotals:
    return AnalyticsTotals(
        currency=currency,
        transaction_count=0,
        money_in=ZERO,
        money_out=ZERO,
        net_movement=ZERO,
        transfer_volume=ZERO,
        transfer_in=ZERO if account_selected else None,
        transfer_out=ZERO if account_selected else None,
    )


def _bucket_starts(
    date_from: date,
    date_to: date,
    interval: Literal["week", "month"],
) -> list[date]:
    if interval == "week":
        bucket = date_from - timedelta(days=date_from.weekday())
    else:
        bucket = date(date_from.year, date_from.month, 1)

    buckets = []
    while bucket <= date_to:
        buckets.append(bucket)
        if interval == "week":
            bucket += timedelta(days=7)
        elif bucket.month == 12:
            bucket = date(bucket.year + 1, 1, 1)
        else:
            bucket = date(bucket.year, bucket.month + 1, 1)
    return buckets


class AnalyticsService:
    @staticmethod
    async def generate_overview(
        session: AsyncSession,
        *,
        user_id: UUID,
        account_id: UUID | None,
        date_from: date | None,
        date_to: date | None,
        interval: Literal["week", "month"],
        redis: Redis | None = None,
    ) -> AnalyticsResponse:
        if account_id is not None:
            await AccountService.get_account(session, user_id, account_id)

        today = datetime.now(ANALYTICS_TIMEZONE).date()
        if date_from is None and date_to is None:
            date_to = today
            date_from = today - timedelta(days=29)
        elif date_from is None or date_to is None:
            raise ValueError("date_from and date_to must be provided together")

        if date_from > date_to:
            raise ValueError("date_from cannot be later than date_to")

        cached_response = await AnalyticsCache.get(
            redis,
            user_id=user_id,
            account_id=account_id,
            date_from=date_from.isoformat(),
            date_to=date_to.isoformat(),
            interval=interval,
        )
        if cached_response is not None:
            return cached_response

        period_days = (date_to - date_from).days + 1
        previous_date_to = date_from - timedelta(days=1)
        previous_date_from = previous_date_to - timedelta(
            days=period_days - 1
        )
        timezone = ANALYTICS_TIMEZONE.key

        currencies = await AnalyticsRepository.get_currencies(
            session,
            user_id=user_id,
            account_id=account_id,
        )
        aggregates = await AnalyticsRepository.get_aggregates(
            session,
            user_id=user_id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            previous_date_from=previous_date_from,
            interval=interval,
            timezone=timezone,
        )
        largest_rows = await AnalyticsRepository.get_largest_transactions(
            session,
            user_id=user_id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            timezone=timezone,
        )

        current_totals = {
            currency: _empty_totals(currency, account_id is not None)
            for currency in currencies
        }
        previous_totals = {
            currency: _empty_totals(currency, account_id is not None)
            for currency in currencies
        }
        trends = {
            (currency, bucket): AnalyticsTrendPoint(
                bucket_start=bucket,
                currency=currency,
                money_in=ZERO,
                money_out=ZERO,
                net_movement=ZERO,
                transfer_volume=ZERO,
                transfer_in=ZERO if account_id is not None else None,
                transfer_out=ZERO if account_id is not None else None,
            )
            for currency in currencies
            for bucket in _bucket_starts(date_from, date_to, interval)
        }
        distributions: dict[
            tuple[str, str], AnalyticsTypeDistribution
        ] = {}

        for row in aggregates:
            period = str(row["period"])
            currency = str(row["currency"])
            transaction_type = str(row["transaction_type"])
            transaction_count_value = row["transaction_count"]
            if not isinstance(transaction_count_value, int):
                raise TypeError("Analytics transaction count must be an integer")
            transaction_count = transaction_count_value
            total_amount = _decimal(row["total_amount"])
            money_in = _decimal(row["money_in"])
            money_out = _decimal(row["money_out"])
            transfer_volume = _decimal(row["transfer_volume"])
            transfer_in = _decimal(row["transfer_in"])
            transfer_out = _decimal(row["transfer_out"])

            totals = (
                current_totals[currency]
                if period == "current"
                else previous_totals[currency]
            )
            totals.transaction_count += transaction_count
            totals.money_in += money_in
            totals.money_out += money_out
            totals.net_movement += money_in - money_out
            totals.transfer_volume += transfer_volume
            if totals.transfer_in is not None and totals.transfer_out is not None:
                totals.transfer_in += transfer_in
                totals.transfer_out += transfer_out

            bucket = row["bucket_start"]
            if period != "current" or bucket is None:
                continue

            if not isinstance(bucket, datetime):
                raise TypeError("Analytics trend bucket must be a datetime")
            bucket_date = bucket.date()
            trend_key = (currency, bucket_date)
            trend = trends[trend_key]
            trend.money_in += money_in
            trend.money_out += money_out
            trend.net_movement += money_in - money_out
            trend.transfer_volume += transfer_volume
            if trend.transfer_in is not None and trend.transfer_out is not None:
                trend.transfer_in += transfer_in
                trend.transfer_out += transfer_out

            distribution_key = (currency, transaction_type)
            distribution = distributions.get(distribution_key)
            if distribution is None:
                distribution = AnalyticsTypeDistribution.model_validate(
                    {
                        "transaction_type": transaction_type,
                        "currency": currency,
                        "transaction_count": 0,
                        "total_amount": ZERO,
                    }
                )
                distributions[distribution_key] = distribution
            distribution.transaction_count += transaction_count
            distribution.total_amount += total_amount

        summaries = []
        for currency in currencies:
            current = current_totals[currency]
            previous = previous_totals[currency]
            summaries.append(
                AnalyticsSummary(
                    currency=currency,
                    current=current,
                    previous=previous,
                    change=AnalyticsChanges(
                        money_in=current.money_in - previous.money_in,
                        money_in_percent=_percent_change(
                            current.money_in,
                            previous.money_in,
                        ),
                        money_out=current.money_out - previous.money_out,
                        money_out_percent=_percent_change(
                            current.money_out,
                            previous.money_out,
                        ),
                        net_movement=(
                            current.net_movement - previous.net_movement
                        ),
                        net_movement_percent=_percent_change(
                            current.net_movement,
                            previous.net_movement,
                        ),
                        transfer_volume=(
                            current.transfer_volume - previous.transfer_volume
                        ),
                        transfer_volume_percent=_percent_change(
                            current.transfer_volume,
                            previous.transfer_volume,
                        ),
                    ),
                )
            )

        largest_transactions = [
            AnalyticsLargestTransaction.model_validate(row)
            for row in largest_rows
        ]
        response = AnalyticsResponse(
            date_from=date_from,
            date_to=date_to,
            previous_date_from=previous_date_from,
            previous_date_to=previous_date_to,
            timezone=timezone,
            interval=interval,
            account_id=account_id,
            summary=summaries,
            trends=sorted(
                trends.values(),
                key=lambda point: (point.bucket_start, point.currency),
            ),
            type_distribution=sorted(
                distributions.values(),
                key=lambda item: (item.currency, item.transaction_type),
            ),
            largest_transactions=largest_transactions,
        )
        await AnalyticsCache.set(
            redis,
            user_id=user_id,
            account_id=account_id,
            date_from=date_from.isoformat(),
            date_to=date_to.isoformat(),
            interval=interval,
            response=response,
        )
        return response
