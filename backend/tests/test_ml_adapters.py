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
