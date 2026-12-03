from datetime import date
from typing import Literal

from pydantic import BaseModel

Period = Literal["day", "week", "month"]
TxType = Literal["expense", "income"]


class DailyPoint(BaseModel):
    date: date
    amount: float
