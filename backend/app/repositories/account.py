from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account


class AccountRepository:
    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        account_number: str,
        user_id: UUID,
        account_type: str,
        account_name: str | None,
    ) -> Account:
        account = Account(
            account_number=account_number,
            user_id=user_id,
            account_type=account_type,
            account_name=account_name,
        )

        session.add(account)
        await session.flush()

        return account

    @staticmethod
    async def get_by_id_and_user(
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> Account | None:
        query = select(Account).where(
            Account.id == account_id,
            Account.user_id == user_id,
        )

        if for_update:
            query = query.with_for_update()

        result = await session.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_account_number(
        session: AsyncSession, account_number: str
    ) -> Account | None:
        result = await session.execute(
            select(Account).where(Account.account_number == account_number)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_all_by_user(
        session: AsyncSession, user_id: UUID, *, include_closed: bool = True
    ) -> list[Account]:
        query = select(Account).where(Account.user_id == user_id)

        if not include_closed:
            query = query.where(Account.status == "active")

        result = await session.execute(query.order_by(Account.created_at.desc()))
        return list(result.scalars().all())

    @staticmethod
    async def update(
        session: AsyncSession, account: Account, *, account_name: str | None
    ) -> Account:
        account.account_name = account_name

        await session.flush()
        return account

    @staticmethod
    async def close(
        session: AsyncSession,
        account: Account,
        *,
        reason: str,
        closed_at: datetime,
    ) -> Account:
        account.status = "closed"
        account.closure_reason = reason
        account.closed_at = closed_at
        await session.flush()
        return account
