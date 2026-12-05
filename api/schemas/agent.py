from datetime import datetime
from typing import Optional

from api.bank_accounts import BankAccountIn, BankAccountRead
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AgentBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    name_en: Optional[str] = Field(default=None, max_length=150)
    name_ar: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[EmailStr] = None
    national_id: Optional[str] = Field(default=None, max_length=20)
    bank_name: Optional[str] = Field(default=None, max_length=100)
    iban: Optional[str] = Field(default=None, max_length=34)
    notes: Optional[str] = None
    notes_en: Optional[str] = None
    notes_ar: Optional[str] = None


class AgentCreate(AgentBase):
    # Several IBANs, each linkable to buildings. None = client only sent iban/bank_name.
    bank_accounts: Optional[list[BankAccountIn]] = None


class AgentUpdate(AgentBase):
    bank_accounts: Optional[list[BankAccountIn]] = None


class AgentRead(AgentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    bank_accounts: list[BankAccountRead] = []
    email: Optional[str] = Field(default=None, max_length=120)
