"""Smoke tests for the dashboard.

pytest -q                                             # mock mode
SPENDWISE_API_URL=http://localhost:8000 pytest -q     # + real backend test
"""
from streamlit.testing.v1 import AppTest

PAGES = ["Overview", "Add transaction", "History", "Forecast", "Alerts"]


def _app():
    return AppTest.from_file("app.py", default_timeout=60).run()


def test_all_pages_render(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    for page in PAGES:
        at = _app()
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, page


def test_add_transaction_auto_category(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    at = _app()
    at.sidebar.radio[0].set_value("Add transaction").run()
    at.number_input[0].set_value(45000)
    at.text_input[0].set_value("Yandex Go taksi")
    at.button[0].click().run()
    assert "transport" in at.success[0].value


def test_forecast_periods_for_all_users(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    for i in range(4):
        at = _app()
        at.sidebar.selectbox[0].select_index(i).run()
        at.sidebar.radio[0].set_value("Forecast").run()
        for p in ["day", "week", "month"]:
            at.radio[0].set_value(p).run()
            assert not at.exception


# ---------------------------------------------------------------- against the real backend
# Runs only when the API is up:  SPENDWISE_API_URL=http://localhost:8000 pytest -q
import os  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.skipif(not os.getenv("SPENDWISE_API_URL"), reason="SPENDWISE_API_URL not set")
def test_all_pages_with_backend():
    for page in PAGES:
        at = _app()
        assert "API" in " ".join(c.value for c in at.sidebar.caption)
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, page
        assert not at.error, (page, [e.value for e in at.error])
