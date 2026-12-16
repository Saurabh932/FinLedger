import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app

settings = get_settings()


async def reset_test_data(engine) -> None:
    async with engine.connect() as connection:
        await connection.execute(
            text(
                "DELETE FROM ledger_entries WHERE transaction_id IN "
                "(SELECT id FROM journal_transactions "
                "WHERE reversal_of_id IS NOT NULL)"
            )
        )
        await connection.execute(
            text(
                "DELETE FROM journal_transactions "
                "WHERE reversal_of_id IS NOT NULL"
            )
        )
        await connection.execute(text("DELETE FROM ledger_entries"))
        await connection.execute(text("DELETE FROM journal_transactions"))
        await connection.execute(text("DELETE FROM ledger_accounts WHERE is_system = false"))
        await connection.execute(text("DELETE FROM statement_export_jobs"))
        await connection.execute(text("DELETE FROM accounts"))
        await connection.execute(text("DELETE FROM refresh_sessions"))
        await connection.execute(text("DELETE FROM users"))
        await connection.commit()


@pytest_asyncio.fixture
async def db_session():
    """Provide an isolated db session for each test."""
    if not settings.TEST_DATABASE_URL:
        raise RuntimeError("TEST_DATABASE_URL is not configured.")

    test_engine = create_async_engine(
        settings.TEST_DATABASE_URL,
        pool_pre_ping=True,
    )
    await reset_test_data(test_engine)

    async with test_engine.connect() as connection:
        transaction = await connection.begin()

        try:
            async with AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session

        finally:
            if transaction.is_active:
                await transaction.rollback()

    await test_engine.dispose()


@pytest_asyncio.fixture
async def client(db_session):
    """Provide an HTTP client with the test database dependency."""

    async def override_get_db():
        yield db_session

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


@pytest_asyncio.fixture
async def concurrent_session_factory():
    """Create independent sessions for PostgreSQL concurrency tests."""
    if not settings.TEST_DATABASE_URL:
        raise RuntimeError("TEST_DATABASE_URL is not configured.")

    test_engine = create_async_engine(
        settings.TEST_DATABASE_URL,
        pool_pre_ping=True,
    )
    await reset_test_data(test_engine)

    session_factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    try:
        yield session_factory
    finally:
        await test_engine.dispose()


@pytest_asyncio.fixture
async def concurrent_client(concurrent_session_factory):
    """Give every API request its own independent database session."""

    async def override_get_db():
        async with concurrent_session_factory() as session:
            yield session

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=app)

        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)