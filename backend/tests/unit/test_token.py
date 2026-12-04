from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.tokens import create_access_token, decode_access_token

settings = get_settings()


def test_create_access_token_returns_string():
    token = create_access_token("test-user-id")

    assert isinstance(token, str)
    assert len(token) > 0


def test_decode_access_token_returns_expected_subject():
    token = create_access_token("test-user-id")

    payload = decode_access_token(token)

    assert payload["sub"] == "test-user-id"
    assert "iat" in payload
    assert "exp" in payload


def test_decode_access_token_rejects_invalid_token():
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("this.is.not-a-valid-token")


def test_decode_access_token_rejects_wrong_signature():
    token = jwt.encode(
        {
            "sub": "test-user-id",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "incorrect-secret-key-for-testing-32-bytes",
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


def test_decode_access_token_rejects_expired_token():
    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": "test-user-id",
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_decode_access_token_rejects_missing_required_claims():
    token = jwt.encode(
        {"sub": "test-user-id"},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)
