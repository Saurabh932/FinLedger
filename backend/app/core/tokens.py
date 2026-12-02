import jwt
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings

setting = get_settings()

def create_access_token(subject:str) -> str:
    """
    Create a JWT access token with the given subject (user identifier).
    
    Args:
        subject (str): The subject for which the token is being created (usually user ID or email).
    
    Returns:
        str: A JWT access token as a string.
    """
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=setting.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub":subject,
        "iat":now,
        "exp":expires_at
    }

    return jwt.encode(
        payload,
        setting.JWT_SECRET_KEY,
        algorithm=setting.JWT_ALGORITHM
    )

    def decode_access_token(token:str) -> dict:
        return jwt.decode(
            token,
            setting.JWT_SECRET_KEY,
            algorithms=[setting.JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]}
        )