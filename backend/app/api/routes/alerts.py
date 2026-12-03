from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.alert import AlertsOut
from app.services.alert_service import AlertService

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=AlertsOut)
def get_alerts(
    user_id: int,
    as_of: date | None = Query(None, description="Default: the user's last transaction date"),
    db: Session = Depends(get_db),
):
    """Overspending warnings for the user (empty list = all good)."""
    return AlertService(db).alerts(user_id, as_of)
