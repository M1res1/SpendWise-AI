from datetime import date, timedelta

import pytest

from app.ml import forecaster
from app.ml.categorizer import keyword_categorize


@pytest.mark.parametrize("text,expected", [
    ("Korzinka do'koni xaridi", "food"),
    ("Оплата такси Yandex Go", "transport"),
    ("Benzin Gaz AZS", "transport"),
    ("Kommunal to'lov (Gaz)", "bills"),
    ("Интернет Uztelecom", "bills"),
    ("Evos fast food", "food"),
    ("Перевод на карту Азиз", "transfer"),
    ("Аптека Grand Pharm", "health"),
    ("Najot Ta'lim kurs to'lovi", "education"),
    ("Подписка Netflix", "entertainment"),
    ("Покупка Wildberries", "shopping"),
    ("Soch Salon xizmat", "other"),
])
def test_keyword_categorize(text, expected):
    assert keyword_categorize(text) == expected


def test_forecaster_uses_team_model_with_history(monkeypatch):
    seen = {}

    def fake(user_id, period, history):
        seen["n"] = len(history)
        return {"predicted_amount": 123.0, "daily": [1, 2, 3, 4, 5, 6, 7], "model": "lstm-v1"}

    monkeypatch.setattr(forecaster, "_model_fn", lambda: fake)
    hist = [(date(2026, 11, 1) + timedelta(days=i), 10.0) for i in range(120)]
    r = forecaster.forecast(1, "week", hist, date(2026, 11, 22))
    assert (r.predicted_amount, r.model, len(r.daily), seen["n"]) == (123.0, "lstm-v1", 7, 120)


def test_forecaster_falls_back_when_model_crashes(monkeypatch):
    def broken(user_id, period):
        raise RuntimeError("weights missing")

    monkeypatch.setattr(forecaster, "_model_fn", lambda: broken)
    hist = [(date(2026, 11, 1) + timedelta(days=i), 10.0) for i in range(30)]
    r = forecaster.forecast(1, "day", hist, date(2026, 11, 30))
    assert r.model.startswith("baseline") and r.predicted_amount == 10.0


def _load_real_forecast():
    # conftest points MODELS_DIR at an empty folder, so load the file directly
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "models" / "forecast" / "forecast.py"
    spec = importlib.util.spec_from_file_location("real_forecast", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.forecast


def test_real_forecast_model_through_backend_adapter(monkeypatch):
    """models/forecast/forecast.py (pure-Python LSTM) works with the backend adapter."""
    monkeypatch.setattr(forecaster, "_model_fn", _load_real_forecast)
    hist = [(date(2026, 8, 1) + timedelta(days=i), 100_000.0 if i % 3 else 0.0)
            for i in range(120)]
    for period, days in forecaster.PERIOD_DAYS.items():
        r = forecaster.forecast(1, period, hist, hist[-1][0])
        assert r.model.startswith("lstm") and len(r.daily) == days
        assert all(v >= 0 for _, v in r.daily)
        assert r.predicted_amount == pytest.approx(sum(v for _, v in r.daily), abs=1)
    # ~66,700 UZS/day on average: the month forecast must be in a sensible range
    assert 0.4e6 < forecaster.forecast(1, "month", hist, hist[-1][0]).predicted_amount < 6e6


def test_categorizer_falls_back_to_keywords_when_model_crashes(monkeypatch):
    from app.ml import categorizer

    def broken(text):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(categorizer, "_model_fn", lambda: broken)
    assert categorizer.categorize("Yandex Go taksi") == "transport"


def test_categorizer_uses_model_label(monkeypatch):
    from app.ml import categorizer

    monkeypatch.setattr(categorizer, "_model_fn", lambda: lambda text: " Health\n")
    assert categorizer.categorize("Korzinka") == "health"  # model wins over keywords
