from datetime import date

from pydantic import BaseModel, Field


class CategoryStat(BaseModel):
    category: str
    total: float
    count: int
    share: float = Field(..., description="Fraction of all spending in the range (0-1)")


class CategoryStats(BaseModel):
    user_id: int
    date_from: date | None
    date_to: date | None
    total: float
    categories: list[CategoryStat]
