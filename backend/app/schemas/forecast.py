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
    model: str
    daily: list[DailyPoint]
    history: list[DailyPoint] = Field(
        ..., description="Actual daily spending of the last 30 days (for the chart)")
