from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.status import HTTP_201_CREATED

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.account import AccountCreate, AccountResponse, AccountUpdate
from app.services.account import (
    AccountAlreadyClosedError,
    AccountHasBalanceError,
    AccountNotFoundError,
    AccountNumberGenerationError,
    AccountService,
)

router = APIRouter(prefix="/accounts", tags=["Accounts"])

DatabaseSession = Annotated[AsyncSession, Depends(get_db)]
AuthenticatedUser = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=AccountResponse, status_code=HTTP_201_CREATED)
async def create_account(account_data: AccountCreate, session: DatabaseSession, current_user: AuthenticatedUser) -> AccountResponse:
    try:
        account = await AccountService.create_account(session, current_user.id, account_data)
        return AccountResponse.model_validate(account)

    except AccountNumberGenerationError as exc:
        raise HTTPException(
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc


@router.get("", response_model=list[AccountResponse])
async def get_accounts(session: DatabaseSession, current_user: AuthenticatedUser, include_closed: Annotated[bool, Query()]=True) -> list[AccountResponse]:
    accounts = await AccountService.get_accounts(session, current_user.id, include_closed=include_closed)

    return [
        AccountResponse.model_validate(account)
        for account in accounts
    ]


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(account_id: UUID, session: DatabaseSession, current_user: AuthenticatedUser) -> AccountResponse:
    try:
        account = await AccountService.get_account(session, current_user.id, account_id)
        return AccountResponse.model_validate(account)

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc)
        ) from exc


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(account_id: UUID, account_data: AccountUpdate, session: DatabaseSession, current_user: AuthenticatedUser) -> AccountResponse:
    try:
        account = await AccountService.update_account(session, current_user.id, account_id, account_data)
        return AccountResponse.model_validate(account)

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code = status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except AccountAlreadyClosedError as exc:
        raise HTTPException(
            status_code = status.HTTP_409_CONFLICT,
            detail=str(exc)
        ) from exc


@router.patch("/{account_id}/close", response_model=AccountResponse)
async def close_account(account_id: UUID, session: DatabaseSession, current_user: AuthenticatedUser) -> AccountResponse:
    try:
        account = await AccountService.close_account(session, current_user.id, account_id)
        return AccountResponse.model_validate(account)

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc)
        ) from exc

    except AccountAlreadyClosedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc)
        ) from exc

    except AccountHasBalanceError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc)
        ) from exc