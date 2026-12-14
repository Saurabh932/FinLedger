
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.journal_transaction import JournalTransaction


class JournalTransactionRepository:

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        transaction_type: str,
        created_by: UUID,
        idempotency_key: str | None = None,
        request_fingerprint: str | None = None,
        description: str | None = None,
        reversal_of_id: UUID | None = None,
    ) -> JournalTransaction:
        transaction = JournalTransaction(
            reference=str(uuid4()),
            transaction_type=transaction_type,
            status="posted",
            created_by=created_by,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            description=description,
            reversal_of_id=reversal_of_id,
        )

        session.add(transaction)
        await session.flush()
        return transaction

    @staticmethod
    async def get_by_idempotency_key(
        session: AsyncSession,
        *,
        created_by: UUID,
        idempotency_key: str,
    ) -> JournalTransaction | None:
        result = await session.execute(
            select(JournalTransaction).where(
                JournalTransaction.created_by == created_by,
                JournalTransaction.idempotency_key == idempotency_key,
            )
        )
        return result.scalar_one_or_none()
