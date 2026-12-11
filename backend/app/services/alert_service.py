"""Overspending alerts.

1. overspending    - next 30 days forecast > monthly income (danger) or > 90% (warning)
2. income_pace     - this calendar month's spending already above / on pace above income
3. category_spike  - a category's last 30 days > 2x its usual 30-day spending
                     (measured over up to 90 days before that)
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.repositories.transaction_repository import TransactionRepository
from app.schemas.alert import Alert, AlertsOut
from app.services.forecast_service import ForecastService
from app.services.user_service import UserService

WARNING_SHARE = 0.9
SPIKE_RATIO = 2.0
SPIKE_MIN_AMOUNT = 200_000  # UZS: ignore tiny categories
SPIKE_RECENT_DAYS = 30
SPIKE_HISTORY_DAYS = 120  # "usual" = monthly average over the 90 days before the last 30
MAX_SPIKE_ALERTS = 3


def fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ") + " UZS"


class AlertService:
    def __init__(self, db: Session):
        self.transactions = TransactionRepository(db)
        self.forecasts = ForecastService(db)
        self.user_service = UserService(db)

    def alerts(self, user_id: int, as_of: date | None) -> AlertsOut:
        user = self.user_service.get(user_id)
        as_of = as_of or self.forecasts.reference_date(user_id)
        income, _ = self.forecasts.income_this_month(user, as_of)
        alerts: list[Alert] = []
        if income > 0:
            alerts += self._overspending(user_id, income, as_of)
            alerts += self._income_pace(user_id, income, as_of)
        alerts += self._category_spikes(user_id, as_of)
        return AlertsOut(user_id=user_id, as_of=as_of, alerts=alerts)

    def _overspending(self, user_id: int, income: float, as_of: date) -> list[Alert]:
        predicted = self.forecasts.predict(user_id, "month", as_of)[0].predicted_amount
        if predicted > income:
            return [Alert(type="overspending", severity="danger", amount=predicted,
                          limit=income,
                          message=f"Forecast for the next 30 days is {fmt(predicted)}, "
                                  f"more than your income this month ({fmt(income)}).")]
        if predicted > WARNING_SHARE * income:
            return [Alert(type="overspending", severity="warning", amount=predicted,
                          limit=income,
                          message=f"Forecast for the next 30 days is {fmt(predicted)}, "
                                  f"over {WARNING_SHARE:.0%} of your income this month.")]
        return []

    def _income_pace(self, user_id: int, income: float, as_of: date) -> list[Alert]:
        rows = self.transactions.expenses_by_category(user_id, as_of.replace(day=1), as_of)
        spent = sum(t for _, t, _ in rows)
        if spent > income:
            return [Alert(type="income_pace", severity="danger", amount=spent, limit=income,
                          message=f"You already spent {fmt(spent)} this month, "
                                  f"more than your income.")]
        if as_of.day >= 5 and spent / as_of.day * 30 > income:
            return [Alert(type="income_pace", severity="warning", amount=spent, limit=income,
                          message=f"{fmt(spent)} spent in {as_of.day} days: at this pace "
                                  f"the month will cost more than your income.")]
        return []

    def _category_spikes(self, user_id: int, as_of: date) -> list[Alert]:
        recent_start = as_of - timedelta(days=SPIKE_RECENT_DAYS - 1)
        before_end = recent_start - timedelta(days=1)
        first = self.transactions.first_date(user_id)
        if first is None:
            return []
        before_start = max(first, as_of - timedelta(days=SPIKE_HISTORY_DAYS - 1))
        covered = (before_end - before_start).days + 1
        if covered < SPIKE_RECENT_DAYS:  # not enough history to know what is "usual"
            return []
        recent = self.transactions.expenses_by_category(user_id, recent_start, as_of)
        usual = {c: t / covered * SPIKE_RECENT_DAYS for c, t, _ in
                 self.transactions.expenses_by_category(user_id, before_start, before_end)}
        out = []
        for cat, amount, _ in sorted(recent, key=lambda r: -r[1]):
            avg = usual.get(cat, 0.0)
            if amount >= SPIKE_MIN_AMOUNT and avg > 0 and amount > SPIKE_RATIO * avg:
                out.append(Alert(
                    type="category_spike", severity="info", category=cat, amount=amount,
                    limit=round(avg, 2),
                    message=f"{cat.capitalize()}: {fmt(amount)} in the last 30 days, "
                            f"{amount / avg:.1f}x your usual {fmt(avg)}."))
        return out[:MAX_SPIKE_ALERTS]
