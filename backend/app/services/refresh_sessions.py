
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.repositories.user import UserRepository

settings = get_settings()


class RefreshTokenError(Exception):
    pass


class RefreshSessionService:
    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    async def create(
        session: AsyncSession,
        user: User,
    ) -> str:
        raw_token = secrets.token_urlsafe(48)
        now = datetime.now(UTC)

        refresh_session = RefreshSession(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash=RefreshSessionService._hash_token(raw_token),
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )

        session.add(refresh_session)
        await session.commit()

        return raw_token

    @staticmethod
    async def rotate(
        session: AsyncSession,
        raw_token: str,
    ) -> tuple[User, str]:
        token_hash = RefreshSessionService._hash_token(raw_token)

        result = await session.execute(
            select(RefreshSession)
            .where(RefreshSession.token_hash == token_hash)
            .with_for_update()
        )
        current = result.scalar_one_or_none()

        if current is None:
            raise RefreshTokenError("Invalid refresh token")

        now = datetime.now(UTC)

        # A revoked token being presented again indicates token reuse.
        if current.revoked_at is not None:
            await session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == current.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            raise RefreshTokenError("Refresh token reuse detected")

        if current.expires_at <= now:
            current.revoked_at = now
            await session.commit()
            raise RefreshTokenError("Refresh token expired")

        user = await UserRepository.get_by_id(session, current.user_id)

        if user is None or not user.is_active:
            await session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == current.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            raise RefreshTokenError("User is unavailable")

        replacement_token = secrets.token_urlsafe(48)
        replacement = RefreshSession(
            user_id=current.user_id,
            family_id=current.family_id,
            token_hash=RefreshSessionService._hash_token(replacement_token),
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )

        session.add(replacement)
        await session.flush()

        current.revoked_at = now
        current.replaced_by_id = replacement.id

        await session.commit()

        return user, replacement_token

    @staticmethod
    async def revoke_family(
        session: AsyncSession,
        raw_token: str,
    ) -> None:
        token_hash = RefreshSessionService._hash_token(raw_token)

        result = await session.execute(
            select(RefreshSession)
            .where(RefreshSession.token_hash == token_hash)
        )
        current = result.scalar_one_or_none()

        if current is None:
            return

        await session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.family_id == current.family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        await session.commit()
