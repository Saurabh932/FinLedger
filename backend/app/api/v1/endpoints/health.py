import asyncio
from typing import Annotated

from celery.exceptions import CeleryError  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, HTTPException, Request
from kombu.exceptions import OperationalError as KombuOperationalError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.celery_app import celery_app
from app.core.cache import get_redis_client
from app.core.config import get_settings
from app.core.metrics import database_up, redis_up, worker_up
from app.db.session import get_db
from app.models.health import HealthResponse

router = APIRouter(prefix="/health", tags=["Health"])
settings = get_settings()


@router.get("", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="Healthy!",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
    )


@router.get("/ready", tags=["Health"])
async def readiness_check(
    session: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
) -> dict[str, object]:
    dependencies: dict[str, str] = {}
    try:
        await session.execute(text("SELECT 1"))
        dependencies["database"] = "connected"
        database_up.set(1)
    except SQLAlchemyError:
        dependencies["database"] = "unavailable"
        database_up.set(0)

    redis: Redis | None = get_redis_client(request)
    if redis is None:
        dependencies["redis"] = "unavailable"
        redis_up.set(0)
    else:
        try:
            await redis.ping()
            dependencies["redis"] = "connected"
            redis_up.set(1)
        except RedisError, TimeoutError:
            dependencies["redis"] = "unavailable"
            redis_up.set(0)

    worker_available = await asyncio.to_thread(_worker_is_available)
    worker_up.set(int(worker_available))
    dependencies["worker"] = "connected" if worker_available else "unavailable"
    if any(state != "connected" for state in dependencies.values()):
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "dependencies": dependencies},
        )

    return {"status": "ready", "dependencies": dependencies}


def _worker_is_available() -> bool:
    try:
        inspector = celery_app.control.inspect(timeout=1.0)
        return bool(inspector and inspector.ping())
    except CeleryError, KombuOperationalError, OSError, TimeoutError:
        return False
