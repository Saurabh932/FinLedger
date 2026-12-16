import re
import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

import structlog
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse

from app.api.v1.endpoints.router import api_router
from app.core.cache import get_redis_client
from app.core.config import get_settings
from app.core.logging import configure_logging, logger
from app.core.metrics import (
    database_up,
    redis_up,
    statement_export_jobs,
)
from app.db.session import get_db
from app.models.statement_export_job import StatementExportJob

settings = get_settings()
configure_logging()
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_client = Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
        socket_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
    )
    app.state.redis = redis_client
    await logger.ainfo(
        "application_started",
        application=settings.APP_NAME,
        environment=settings.ENVIRONMENT,
    )

    try:
        yield
    finally:
        await redis_client.aclose()
        await logger.ainfo("application_stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-CSRF-Token",
            "Idempotency-Key",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        requested_id = request.headers.get("X-Request-ID", "")
        request_id = (
            requested_id
            if _REQUEST_ID_PATTERN.fullmatch(requested_id)
            else str(uuid4())
        )
        request.state.request_id = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors = [
            {
                "loc": error.get("loc", ()),
                "msg": error.get("msg", "Invalid input"),
                "type": error.get("type", "value_error"),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={"detail": errors},
            headers={"X-Request-ID": request.state.request_id},
        )

    @app.exception_handler(Exception)
    async def internal_error_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.error(
            "unhandled_application_error",
            request_id=request.state.request_id,
            error_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
            headers={"X-Request-ID": request.state.request_id},
        )

    app.include_router(
        api_router,
        prefix=settings.API_V1_PREFIX,
    )

    if settings.METRICS_BEARER_TOKEN:
        Instrumentator().instrument(app)

        @app.get("/metrics", include_in_schema=False)
        async def metrics(
            session: Annotated[AsyncSession, Depends(get_db)],
            redis: Annotated[Redis | None, Depends(get_redis_client)],
            authorization: Annotated[str | None, Header()] = None,
        ) -> Response:
            expected = f"Bearer {settings.METRICS_BEARER_TOKEN}"
            if authorization is None or not secrets.compare_digest(
                authorization,
                expected,
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Metrics authentication required",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            try:
                counts = await session.execute(
                    select(
                        StatementExportJob.status,
                        func.count(StatementExportJob.id),
                    ).group_by(StatementExportJob.status)
                )
                database_up.set(1)
            except SQLAlchemyError as exc:
                database_up.set(0)
                raise HTTPException(
                    status_code=503,
                    detail="Metrics data is unavailable",
                ) from exc
            for status_name in (
                "queued",
                "processing",
                "completed",
                "failed",
                "expired",
            ):
                statement_export_jobs.labels(status=status_name).set(0)
            for status_name, count in counts:
                statement_export_jobs.labels(status=status_name).set(count)

            if redis is None:
                redis_up.set(0)
            else:
                try:
                    await redis.ping()
                    redis_up.set(1)
                except (RedisError, TimeoutError) as exc:
                    redis_up.set(0)
                    await logger.awarning(
                        "metrics_redis_probe_failed",
                        error=type(exc).__name__,
                    )

            return Response(
                content=generate_latest(REGISTRY),
                media_type=CONTENT_TYPE_LATEST,
            )

    return app


app = create_app()
