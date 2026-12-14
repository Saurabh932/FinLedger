import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.tokens import create_access_token
from app.models.user import User

settings = get_settings()


def registration_payload() -> dict:
    return {
        "full_name": "API Test User",
        "email": f"{uuid.uuid4().hex}@example.com",
        "password": "FinLedger@Secure123",
    }


@pytest.mark.asyncio
async def test_register_user_returns_created_response(client: AsyncClient):
    payload = registration_payload()

    response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["full_name"] == payload["full_name"]
    assert data["email"] == payload["email"]
    assert data["role"] == "customer"
    assert data["is_active"] is True
    assert "id" in data
    assert "created_at" in data
    assert "hashed_password" not in data
    assert "password" not in data


@pytest.mark.asyncio
async def test_register_user_rejects_duplicate_email(client: AsyncClient):
    payload = registration_payload()

    first_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    second_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Email is already registered"


@pytest.mark.asyncio
async def test_register_user_rejects_invalid_payload(client: AsyncClient):
    payload = {
        "full_name": "A",
        "email": "not-an-email",
        "password": "short",
    }

    response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_returns_access_token(client: AsyncClient):
    payload = registration_payload()

    registration_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    assert registration_response.status_code == 201

    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )

    assert login_response.status_code == 200

    data = login_response.json()

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == payload["email"]
    assert "hashed_password" not in data["user"]


@pytest.mark.asyncio
async def test_refresh_rotates_session_and_logout_clears_cookies(
    client: AsyncClient,
):
    payload = registration_payload()
    await client.post("/api/v1/auth/register", json=payload)

    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    refresh_token = login_response.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_token = login_response.cookies.get(settings.CSRF_COOKIE_NAME)

    assert login_response.status_code == 200
    assert refresh_token
    assert csrf_token

    login_cookies = login_response.headers.get_list("set-cookie")
    assert any(
        cookie.startswith(f"{settings.REFRESH_COOKIE_NAME}=")
        and f"Path={settings.REFRESH_COOKIE_PATH}" in cookie
        for cookie in login_cookies
    )
    assert any(
        cookie.startswith(f"{settings.CSRF_COOKIE_NAME}=") and "Path=/;" in cookie
        for cookie in login_cookies
    )

    refresh_response = await client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_token},
    )

    assert refresh_response.status_code == 200
    assert refresh_response.json()["access_token"]
    replacement_token = refresh_response.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert replacement_token
    assert replacement_token != refresh_token

    logout_response = await client.post(
        "/api/v1/auth/logout",
        headers={settings.CSRF_HEADER_NAME: csrf_token},
    )

    assert logout_response.status_code == 204
    logout_cookies = logout_response.headers.get_list("set-cookie")
    assert any(
        cookie.startswith(f"{settings.REFRESH_COOKIE_NAME}=")
        and f"Path={settings.REFRESH_COOKIE_PATH}" in cookie
        for cookie in logout_cookies
    )
    assert any(
        cookie.startswith(f"{settings.CSRF_COOKIE_NAME}=") and "Path=/;" in cookie
        for cookie in logout_cookies
    )


@pytest.mark.asyncio
async def test_refresh_rejects_missing_csrf_token(client: AsyncClient):
    response = await client.post("/api/v1/auth/refresh")

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF validation failed"


@pytest.mark.asyncio
async def test_login_rejects_incorrect_password(client: AsyncClient):
    payload = registration_payload()

    await client.post(
        "/api/v1/auth/register",
        json=payload,
    )

    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_login_rejects_nonexistent_email(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "missing@example.com",
            "password": "FinLedger@Secure123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


@pytest.mark.asyncio
async def test_get_current_user_returns_profile(
    client: AsyncClient,
):
    payload = registration_payload()

    registration_response = await client.post(
        "/api/v1/auth/register",
        json=payload,
    )
    user_id = registration_response.json()["id"]

    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": payload["email"],
            "password": payload["password"],
        },
    )
    token = login_response.json()["access_token"]

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == user_id
    assert response.json()["email"] == payload["email"]


@pytest.mark.asyncio
async def test_get_current_user_rejects_missing_token(
    client: AsyncClient,
):
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == ("Invalid or expired authentication token")


@pytest.mark.asyncio
async def test_get_current_user_rejects_invalid_token(
    client: AsyncClient,
):
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_current_user_rejects_inactive_user(
    client: AsyncClient,
    db_session: AsyncSession,
):
    user = User(
        full_name="Inactive User",
        email=f"{uuid.uuid4().hex}@finledger.local",
        hashed_password=hash_password("FinLedger@Secure123"),
        role="customer",
        is_active=False,
    )

    db_session.add(user)
    await db_session.flush()

    token = create_access_token(str(user.id))

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == ("Invalid or expired authentication token")
