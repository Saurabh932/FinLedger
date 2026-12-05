from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AccountType = Literal["savings", "current"]
AccountStatus = Literal["active", 'closed']


class AccountCreate(BaseModel):
    account_type: AccountType
    account_name: str | None = Field(default=None, max_length=100)

    @field_validator("account_name")
    @classmethod
    def normalize_account_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None


class AccountUpdate(BaseModel):
    account_name: str | None = Field(default=None, max_length=100)

    @field_validator("account_name")
    @classmethod
    def normailze_account_name(cls, value:str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_update_fields(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_number: str
    account_type: AccountType
    account_name: str | None
    currency: str
    balance: Decimal
    status: AccountStatus
    created_at: datetime
    updated_at: datetime