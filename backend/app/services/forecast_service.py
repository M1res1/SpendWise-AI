from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.ml import forecaster
from app.ml.forecaster import ForecastResult
from app.models import Prediction
from app.repositories.prediction_repository import PredictionRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.common import DailyPoint
from app.schemas.forecast import ForecastOut
from app.services.income import month_income
from app.services.user_service import UserService


class ForecastService:
    def __init__(self, db: Session):
        self.transactions = TransactionRepository(db)
        self.predictions = PredictionRepository(db)
        self.user_service = UserService(db)

    def reference_date(self, user_id: int) -> date:
        """'Today' for a user: their last transaction date, or today.

        The demo dataset ends on 2026-11-22; using the real today would make
        forecasts from empty weeks.
        """
        return self.transactions.last_date(user_id) or date.today()

    def income_this_month(self, user, as_of: date) -> tuple[float, float]:
        """(income this month, extra beyond the stated monthly income) - see income.py."""
        rows = self.transactions.income_rows(user.id, as_of.replace(day=1), as_of)
        return month_income(float(user.monthly_income), rows)

    def predict(self, user_id: int, period: str,
                as_of: date) -> tuple[ForecastResult, list[tuple[date, float]]]:
        start = as_of - timedelta(days=forecaster.HISTORY_DAYS - 1)
        history = self.transactions.daily_expenses(user_id, start, as_of)
        return forecaster.forecast(user_id, period, history, as_of), history

    def forecast(self, user_id: int, period: str, as_of: date | None) -> ForecastOut:
        """Forecast and save it in the predictions table."""
        user = self.user_service.get(user_id)
        as_of = as_of or self.reference_date(user_id)
        result, history = self.predict(user_id, period, as_of)
        income, extra = self.income_this_month(user, as_of)
        self.predictions.add(Prediction(
            user_id=user_id, period=period, start_date=result.start_date,
            end_date=result.end_date, predicted_amount=result.predicted_amount,
            model_name=result.model))
        return ForecastOut(
            user_id=user_id, period=period, start_date=result.start_date,
            end_date=result.end_date, predicted_amount=result.predicted_amount,
            monthly_income=float(user.monthly_income), income_this_month=income,
            extra_income=extra, model=result.model,
            daily=[DailyPoint(date=d, amount=a) for d, a in result.daily],
            history=[DailyPoint(date=d, amount=a) for d, a in history[-30:]])
