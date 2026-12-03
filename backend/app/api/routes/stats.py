from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.stats import CategoryStats
from app.services.stats_service import StatsService

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/by-category", response_model=CategoryStats)
def by_category(
    user_id: int,
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    db: Session = Depends(get_db),
):
    """Spending (expenses only) per category, biggest first - for the pie chart."""
    return StatsService(db).by_category(user_id, date_from, date_to)
