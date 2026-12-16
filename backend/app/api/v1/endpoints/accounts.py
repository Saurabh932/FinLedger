from datetime import date
from typing import Annotated
from uuid import UUID

from celery.exceptions import CeleryError  # type: ignore[import-untyped]
from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import FileResponse
from kombu.exceptions import OperationalError as KombuOperationalError
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.status import HTTP_201_CREATED

from app.api.dependencies import get_current_user
from app.celery_app import celery_app
from app.core.cache import AnalyticsCache, RedisClient
from app.core.config import get_settings
from app.core.logging import logger
from app.db.session import get_db
from app.models.user import User
from app.schemas.account import (
    AccountCloseRequest,
    AccountCreate,
    AccountResponse,
    AccountUpdate,
)
from app.schemas.statement_export import (
    StatementExportJobListResponse,
    StatementExportJobResponse,
    StatementExportRequest,
)
from app.services.account import (
    AccountAlreadyClosedError,
    AccountHasBalanceError,
    AccountNotFoundError,
    AccountNumberGenerationError,
    AccountService,
)
from app.services.account_statement import AccountStatementService
from app.services.statement_export_jobs import (
    StatementExportIdempotencyConflictError,
    StatementExportJobService,
    expire_if_overdue,
)

router = APIRouter(prefix="/accounts", tags=["Accounts"])

DatabaseSession = Annotated[AsyncSession, Depends(get_db)]
AuthenticatedUser = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=AccountResponse, status_code=HTTP_201_CREATED)
async def create_account(
    account_data: AccountCreate,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
    redis: RedisClient,
) -> AccountResponse:
    user_id = current_user.id
    try:
        account = await AccountService.create_account(
            session, user_id, account_data
        )
        await AnalyticsCache.invalidate_user(redis, user_id)
        return AccountResponse.model_validate(account)

    except AccountNumberGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get("", response_model=list[AccountResponse])
async def get_accounts(
    session: DatabaseSession,
    current_user: AuthenticatedUser,
    include_closed: Annotated[bool, Query()] = True,
) -> list[AccountResponse]:
    accounts = await AccountService.get_accounts(
        session, current_user.id, include_closed=include_closed
    )

    return [AccountResponse.model_validate(account) for account in accounts]


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: UUID, session: DatabaseSession, current_user: AuthenticatedUser
) -> AccountResponse:
    try:
        account = await AccountService.get_account(session, current_user.id, account_id)
        return AccountResponse.model_validate(account)

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: UUID,
    account_data: AccountUpdate,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
) -> AccountResponse:
    try:
        account = await AccountService.update_account(
            session, current_user.id, account_id, account_data
        )
        return AccountResponse.model_validate(account)

    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except AccountAlreadyClosedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.patch("/{account_id}/close", response_model=AccountResponse)
async def close_account(
    account_id: UUID,
    payload: AccountCloseRequest,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
) -> AccountResponse:
    try:
        account = await AccountService.close_account(
            session,
            current_user.id,
            account_id,
            payload.reason,
        )
        return AccountResponse.model_validate(account)
    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except AccountAlreadyClosedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except AccountHasBalanceError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get("/{account_id}/statement.pdf")
async def download_account_statement(
    account_id: UUID,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> Response:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="date_from cannot be later than date_to",
        )

    try:
        account, pdf = await AccountStatementService.generate(
            session,
            user_id=current_user.id,
            account_id=account_id,
            date_from=date_from,
            date_to=date_to,
        )
    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        ) from exc

    filename = f"statement-{account.account_number}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/{account_id}/statement-exports",
    response_model=StatementExportJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_statement_export(
    account_id: UUID,
    payload: StatementExportRequest,
    response: Response,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=64,
            pattern=r"^[A-Za-z0-9._:-]+$",
        ),
    ],
) -> StatementExportJobResponse:
    try:
        await AccountService.get_account(session, current_user.id, account_id)
        job, created = await StatementExportJobService.create_or_get(
            session,
            user_id=current_user.id,
            account_id=account_id,
            idempotency_key=idempotency_key,
            date_from=payload.date_from,
            date_to=payload.date_to,
        )
    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        ) from exc
    except StatementExportIdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key was already used for a different request",
        ) from exc

    if job.status == "queued":
        try:
            celery_app.send_task(
                "app.tasks.statement_exports.generate_statement_export",
                args=[str(job.id)],
            )
        except (
            CeleryError,
            KombuOperationalError,
            RedisError,
            OSError,
        ) as exc:
            logger.error(
                "statement_export_dispatch_failed",
                job_id=str(job.id),
                error_type=type(exc).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Statement export queue is temporarily unavailable",
                headers={"Retry-After": "5"},
            ) from exc

    response.status_code = (
        status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK
    )
    return StatementExportJobResponse.model_validate(job)


@router.get(
    "/{account_id}/statement-exports",
    response_model=StatementExportJobListResponse,
)
async def list_statement_exports(
    account_id: UUID,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> StatementExportJobListResponse:
    try:
        await AccountService.get_account(session, current_user.id, account_id)
    except AccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        ) from exc

    jobs = await StatementExportJobService.list_for_account(
        session,
        user_id=current_user.id,
        account_id=account_id,
        limit=limit,
    )
    for job in jobs:
        await expire_if_overdue(session, job)
    return StatementExportJobListResponse(
        items=[StatementExportJobResponse.model_validate(job) for job in jobs]
    )


@router.get(
    "/{account_id}/statement-exports/{job_id}",
    response_model=StatementExportJobResponse,
)
async def get_statement_export(
    account_id: UUID,
    job_id: UUID,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
) -> StatementExportJobResponse:
    job = await StatementExportJobService.get_for_user(
        session,
        user_id=current_user.id,
        account_id=account_id,
        job_id=job_id,
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement export not found",
        )
    await expire_if_overdue(session, job)
    return StatementExportJobResponse.model_validate(job)


@router.get(
    "/{account_id}/statement-exports/{job_id}/download",
    response_class=FileResponse,
)
async def download_statement_export(
    account_id: UUID,
    job_id: UUID,
    session: DatabaseSession,
    current_user: AuthenticatedUser,
) -> FileResponse:
    job = await StatementExportJobService.get_for_user(
        session,
        user_id=current_user.id,
        account_id=account_id,
        job_id=job_id,
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement export not found",
        )
    if job.status == "expired":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Statement export has expired",
        )
    if job.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Statement export is {job.status}",
        )

    await expire_if_overdue(session, job)
    if job.status == "expired":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Statement export has expired",
        )

    artifact_path = get_settings().STATEMENT_EXPORT_DIR / f"{job.id}.pdf"
    if not artifact_path.is_file():
        job.status = "expired"
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Statement export is no longer available",
        )

    account = await AccountService.get_account(session, current_user.id, account_id)
    return FileResponse(
        path=artifact_path,
        media_type="application/pdf",
        filename=f"statement-{account.account_number}.pdf",
        headers={"Cache-Control": "no-store"},
    )
