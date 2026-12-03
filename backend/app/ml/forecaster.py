"""Spending forecast for the next day / week / month.

Uses Islom's forecast() from models/forecast/forecast.py when available,
otherwise a baseline: the average daily spending of the last 30 days.

Accepted interface of Islom's function (either form works):
    forecast(user_id, period)                  -> float | dict
    forecast(user_id, period, history=[...])   -> float | dict
history = list of (date, daily_expense_total) for the last 120 days, oldest first.
A dict result needs "predicted_amount" and may have "daily": [float] and "model": str.
"""
import inspect
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache

from app.core.config import FORECAST_MODULE
from app.ml.loader import load_function

log = logging.getLogger("spendwise.ml.forecaster")

PERIOD_DAYS = {"day": 1, "week": 7, "month": 30}
HISTORY_DAYS = 120
BASELINE_WINDOW = 30


@dataclass
class ForecastResult:
    period: str
    start_date: date
    end_date: date
    predicted_amount: float
    model: str
    daily: list[tuple[date, float]] = field(default_factory=list)


@lru_cache(maxsize=1)
def _model_fn():
    return load_function(FORECAST_MODULE, "forecast")


def active_model() -> str:
    return "lstm" if _model_fn() is not None else "baseline"


def _window(period: str, as_of: date) -> tuple[date, date, int]:
    days = PERIOD_DAYS[period]
    start = as_of + timedelta(days=1)
    return start, start + timedelta(days=days - 1), days


def baseline(history: list[tuple[date, float]], period: str, as_of: date) -> ForecastResult:
    start, end, days = _window(period, as_of)
    window = [v for _, v in history[-BASELINE_WINDOW:]]
    per_day = sum(window) / len(window) if window else 0.0
    daily = [(start + timedelta(days=i), round(per_day, 2)) for i in range(days)]
    return ForecastResult(period, start, end, round(per_day * days, 2),
                          f"baseline-mean{BASELINE_WINDOW}", daily)


def _call_model(fn, user_id: int, period: str, history, as_of: date) -> ForecastResult:
    start, end, days = _window(period, as_of)
    if "history" in inspect.signature(fn).parameters:
        raw = fn(user_id, period, history=history)
    else:
        raw = fn(user_id, period)
    if isinstance(raw, dict):
        daily = [(start + timedelta(days=i), round(float(v), 2))
                 for i, v in enumerate((raw.get("daily") or [])[:days])]
        return ForecastResult(period, start, end, round(float(raw["predicted_amount"]), 2),
                              str(raw.get("model", "lstm")), daily)
    return ForecastResult(period, start, end, round(float(raw), 2), "lstm", [])


def forecast(user_id: int, period: str, history: list[tuple[date, float]],
             as_of: date) -> ForecastResult:
    fn = _model_fn()
    if fn is not None:
        try:
            return _call_model(fn, user_id, period, history, as_of)
        except Exception:
            log.exception("forecast() failed, using baseline")
    return baseline(history, period, as_of)
