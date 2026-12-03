from datetime import date
from typing import Literal

from pydantic import BaseModel


class Alert(BaseModel):
    type: Literal["overspending", "income_pace", "category_spike"]
    severity: Literal["info", "warning", "danger"]
    message: str
    category: str | None = None
    amount: float | None = None
    limit: float | None = None


class AlertsOut(BaseModel):
    user_id: int
    as_of: date
    alerts: list[Alert]
