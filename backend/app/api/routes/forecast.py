from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import Period
from app.schemas.forecast import ForecastOut
from app.services.forecast_service import ForecastService

router = APIRouter(tags=["forecast"])


@router.get("/forecast", response_model=ForecastOut)
def get_forecast(
    user_id: int,
    period: Period = Query("month", description="day = tomorrow, week = next 7 days, "
                                                 "month = next 30 days"),
    as_of: date | None = Query(None, description="Forecast after this date. "
                                                 "Default: the user's last transaction date"),
    db: Session = Depends(get_db),
):
    """Predicted spending for the next period. The result is saved in `predictions`."""
    return ForecastService(db).forecast(user_id, period, as_of)
