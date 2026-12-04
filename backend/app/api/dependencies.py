import jwt
from uuid import UUID
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tokens import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user import UserRepository


bearer_scheme = HTTPBearer(auto_error=False)

async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db)]
    ) -> User:

        unauthorized = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"}
        )

        if credentials is None:
            raise unauthorized

        try:
            payload = decode_access_token(credentials.credentials)
            user_id = UUID(payload["sub"])

        except  (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
            raise unauthorized from None

        user = await UserRepository.get_by_id(session, user_id)

        if user is None or not user.is_active:
            raise unauthorized

        return user