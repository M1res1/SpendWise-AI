from datetime import date as Date

from pydantic import BaseModel, Field, field_validator

from app.core.config import CATEGORY_NAMES
from app.schemas.common import TxType


class TransactionCreate(BaseModel):
    user_id: int
    date: Date = Field(default_factory=Date.today)
    amount: float = Field(..., gt=0, examples=[55_000])
    type: TxType = "expense"
    description: str = Field("", max_length=500, examples=["Korzinka do'koni xaridi"])
    category: str | None = Field(
        None, description="Leave empty to let the model pick the category.", examples=[None])

    @field_validator("category")
    @classmethod
    def known_category(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip().lower()
        if v not in CATEGORY_NAMES:
            raise ValueError(f"category must be one of {CATEGORY_NAMES}")
        return v


class TransactionOut(BaseModel):
    id: int
    user_id: int
    date: Date
    amount: float
    type: TxType
    description: str
    category: str | None
    category_source: str


class TransactionList(BaseModel):
    total: int
    items: list[TransactionOut]
