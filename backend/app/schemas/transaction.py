
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DepositRequest(BaseModel):
    account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    description: str | None = Field(default=None, max_length=255)


class WithdrawalRequest(BaseModel):
    account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    description: str | None = Field(default=None, max_length=255)


class TransferRequest(BaseModel):
    source_account_id: uuid.UUID
    destination_account_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    description: str | None = Field(default=None, max_length=255)


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    transaction_type: Literal[
        "deposit", "withdrawal", "transfer", "reversal"
    ]
    status: str
    description: str | None
    created_at: datetime
    reversal_of_id: uuid.UUID | None = None


class TransactionHistoryItem(TransactionResponse):
    amount: Decimal


class TransactionHistoryResponse(BaseModel):
    items: list[TransactionHistoryItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class TransactionSummaryResponse(BaseModel):
    total_transactions: int
    total_deposits: Decimal
    total_withdrawals: Decimal
    total_transfers: Decimal
    total_reversals: Decimal


class TransactionEntryDetail(BaseModel):
    account_id: uuid.UUID
    account_number: str
    account_type: str
    entry_type: Literal["debit", "credit"]
    amount: Decimal


class TransactionDetailResponse(TransactionResponse):
    amount: Decimal
    entries: list[TransactionEntryDetail]
    reversal_of_reference: str | None = None
    reversed_by_reference: str | None = None
    can_reverse: bool = False