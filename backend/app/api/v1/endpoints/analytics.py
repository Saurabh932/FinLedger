from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.cache import RedisClient
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsResponse
from app.services.account import AccountNotFoundError
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/overview", response_model=AnalyticsResponse)
async def get_analytics_overview(
    session: DbSession,
    current_user: CurrentUser,
    response: Response,
    redis: RedisClient,
    account_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    interval: Annotated[Literal["week", "month"], Query()] = "week",
) -> AnalyticsResponse:
    response.headers["Cache-Control"] = "no-store"
    if (date_from is None) != (date_to is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from and date_to must be provided together.",
        )
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from cannot be later than date_to.",
        )

    try:
        return await AnalyticsService.generate_overview(
            session,
            user_id=current_user.id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
            interval=interval,
            redis=redis,
        )
    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found.",
        ) from exc
