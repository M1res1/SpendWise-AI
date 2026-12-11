from datetime import date

from pydantic import BaseModel, Field

from app.schemas.common import DailyPoint, Period


class ForecastOut(BaseModel):
    user_id: int
    period: Period
    start_date: date
    end_date: date
    predicted_amount: float
    monthly_income: float
    income_this_month: float = Field(
        ..., description="Stated monthly income plus bonuses, transfers and other recorded "
                         "income this month (recorded salary is not counted twice)")
    extra_income: float = Field(..., description="The part beyond the stated monthly income")
    model: str
    daily: list[DailyPoint]
    history: list[DailyPoint] = Field(
        ..., description="Actual daily spending of the last 30 days (for the chart)")
