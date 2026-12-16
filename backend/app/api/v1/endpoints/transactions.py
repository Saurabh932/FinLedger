import hashlib
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.cache import AnalyticsCache, RedisClient
from app.db.session import get_db
from app.models.journal_transaction import JournalTransaction
from app.models.user import User
from app.repositories.transaction_history import TransactionHistoryRepository
from app.schemas.transaction import (
    DepositRequest,
    TransactionDetailResponse,
    TransactionEntryDetail,
    TransactionHistoryItem,
    TransactionHistoryResponse,
    TransactionResponse,
    TransactionSummaryResponse,
    TransferRequest,
    WithdrawalRequest,
)
from app.services.ledger import (
    AccountInactiveError,
    AccountNotFoundError,
    CurrencyMismatchError,
    IdempotencyConflictError,
    InsufficientFundsError,
    InvalidAmountError,
    LedgerAccountNotConfiguredError,
    LedgerError,
    LedgerService,
    SameAccountTransferError,
    SystemAccountNotConfiguredError,
    TransactionAlreadyReversedError,
    TransactionNotFoundError,
    TransactionNotReversibleError,
    UnbalancedTransactionError,
)

router = APIRouter(prefix="/transactions", tags=["Transactions"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def create_request_fingerprint(operation: str, payload: BaseModel) -> str:
    payload_json = payload.model_dump_json(exclude_none=False)
    raw = f"{operation}:{payload_json}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def handle_ledger_error(exc: LedgerError) -> NoReturn:
    if isinstance(exc, InvalidAmountError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if isinstance(exc, IdempotencyConflictError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if isinstance(exc, (SameAccountTransferError, CurrencyMismatchError)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if isinstance(exc, (AccountNotFoundError, TransactionNotFoundError)):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if isinstance(
        exc,
        (
            AccountInactiveError,
            InsufficientFundsError,
            TransactionAlreadyReversedError,
            TransactionNotReversibleError,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    if isinstance(
        exc,
        (LedgerAccountNotConfiguredError, SystemAccountNotConfiguredError),
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ledger configuration is unavailable.",
        ) from exc

    if isinstance(exc, UnbalancedTransactionError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Transaction could not be processed due to an internal ledger error.",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected ledger error occurred.",
    ) from exc


@router.post(
    "/deposit",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def deposit(
    payload: DepositRequest,
    session: DbSession,
    current_user: CurrentUser,
    redis: RedisClient,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=1, max_length=64),
    ] = None,
) -> JournalTransaction:
    user_id = current_user.id
    try:
        transaction = await LedgerService.deposit(
            session,
            user_id=user_id,
            account_id=payload.account_id,
            amount=payload.amount,
            description=payload.description,
            idempotency_key=idempotency_key,
            request_fingerprint=create_request_fingerprint("deposit", payload),
        )
        await AnalyticsCache.invalidate_user(redis, user_id)
        return transaction
    except LedgerError as exc:
        handle_ledger_error(exc)


@router.post(
    "/withdrawal",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def withdrawal(
    payload: WithdrawalRequest,
    session: DbSession,
    current_user: CurrentUser,
    redis: RedisClient,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=1, max_length=64),
    ] = None,
) -> JournalTransaction:
    user_id = current_user.id
    try:
        transaction = await LedgerService.withdrawal(
            session,
            user_id=user_id,
            account_id=payload.account_id,
            amount=payload.amount,
            description=payload.description,
            idempotency_key=idempotency_key,
            request_fingerprint=create_request_fingerprint(
                "withdrawal", payload
            ),
        )
        await AnalyticsCache.invalidate_user(redis, user_id)
        return transaction
    except LedgerError as exc:
        handle_ledger_error(exc)


@router.post(
    "/transfer",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def transfer(
    payload: TransferRequest,
    session: DbSession,
    current_user: CurrentUser,
    redis: RedisClient,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=1, max_length=64),
    ] = None,
) -> JournalTransaction:
    user_id = current_user.id
    try:
        transaction = await LedgerService.transfer(
            session,
            user_id=user_id,
            source_account_id=payload.source_account_id,
            destination_account_id=payload.destination_account_id,
            amount=payload.amount,
            description=payload.description,
            idempotency_key=idempotency_key,
            request_fingerprint=create_request_fingerprint("transfer", payload),
        )
        await AnalyticsCache.invalidate_user(redis, user_id)
        return transaction
    except LedgerError as exc:
        handle_ledger_error(exc)


@router.post(
    "/{transaction_id}/reverse",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_transaction(
    transaction_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
    redis: RedisClient,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=1, max_length=64),
    ] = None,
) -> JournalTransaction:
    user_id = current_user.id
    request_fingerprint = hashlib.sha256(
        f"reverse:{transaction_id}".encode()
    ).hexdigest()
    try:
        transaction = await LedgerService.reverse_transaction(
            db,
            user_id=user_id,
            transaction_id=transaction_id,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        await AnalyticsCache.invalidate_user(redis, user_id)
        return transaction
    except LedgerError as exc:
        handle_ledger_error(exc)


@router.get("/history", response_model=TransactionHistoryResponse)
async def get_transaction_history(
    db: DbSession,
    current_user: CurrentUser,
    account_id: uuid.UUID | None = None,
    transaction_type: Literal[
        "deposit", "withdrawal", "transfer", "reversal"
    ] | None = None,
    search: str | None = Query(default=None, max_length=100),
    min_amount: Annotated[Decimal | None, Query(gt=0)] = None,
    max_amount: Annotated[Decimal | None, Query(gt=0)] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort_by: Literal[
        "created_at", "transaction_type", "reference", "amount"
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> TransactionHistoryResponse:
    if (
        min_amount is not None
        and max_amount is not None
        and min_amount > max_amount
    ):
        raise HTTPException(
            status_code=400,
            detail="min_amount cannot exceed max_amount",
        )

    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="date_from cannot be later than date_to",
        )

    rows, total = await TransactionHistoryRepository.get_transactions(
        db,
        user_id=current_user.id,
        account_id=account_id,
        transaction_type=transaction_type,
        search=search,
        min_amount=min_amount,
        max_amount=max_amount,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )

    items = [
        TransactionHistoryItem(
            id=transaction.id,
            reference=transaction.reference,
            transaction_type=transaction.transaction_type,
            status=transaction.status,
            description=transaction.description,
            created_at=transaction.created_at,
            reversal_of_id=transaction.reversal_of_id,
            amount=amount,
        )
        for transaction, amount in rows
    ]

    return TransactionHistoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )

@router.get("/summary", response_model=TransactionSummaryResponse)
async def get_transaction_summary(
    db: DbSession,
    current_user: CurrentUser,
    account_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="date_from cannot be later than date_to",
        )

    return await TransactionHistoryRepository.get_summary(
        db,
        user_id=current_user.id,
        account_id=account_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/{transaction_id}", response_model=TransactionDetailResponse)
async def get_transaction_detail(
    transaction_id: uuid.UUID,
    db: DbSession,
    current_user: CurrentUser,
):
    result = await TransactionHistoryRepository.get_transaction_detail(
        db,
        transaction_id=transaction_id,
        user_id=current_user.id,
    )

    if result is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    transaction, amount, entries, related_reference = result

    return TransactionDetailResponse(
        id=transaction.id,
        reference=transaction.reference,
        transaction_type=transaction.transaction_type,
        status=transaction.status,
        description=transaction.description,
        created_at=transaction.created_at,
        amount=amount,
        reversal_of_reference=(
            related_reference
            if transaction.reversal_of_id is not None
            else None
        ),
        reversed_by_reference=(
            related_reference
            if transaction.reversal_of_id is None
            else None
        ),
        can_reverse=(
            transaction.created_by == current_user.id
            and transaction.transaction_type
            in {"deposit", "withdrawal", "transfer"}
            and related_reference is None
        ),
        entries=[
            TransactionEntryDetail(
                account_id=account.id,
                account_number=account.account_number,
                account_type=account.account_type,
                entry_type=entry.entry_type,
                amount=entry.amount,
            )
            for entry, account in entries
        ],
    )