from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    name: str | None = Field(None, max_length=100, examples=["Aziz"])
    monthly_income: float = Field(..., ge=0, examples=[5_500_000])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str | None
    monthly_income: float
    created_at: datetime | None
