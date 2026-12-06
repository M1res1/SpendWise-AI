"""Smoke tests for the dashboard (mock mode). Run: pytest -q"""
from streamlit.testing.v1 import AppTest

PAGES = ["Overview", "Add transaction", "History", "Forecast", "Alerts"]


def _app():
    return AppTest.from_file("app.py", default_timeout=60).run()


def test_all_pages_render():
    for page in PAGES:
        at = _app()
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, page


def test_add_transaction_auto_category():
    at = _app()
    at.sidebar.radio[0].set_value("Add transaction").run()
    at.number_input[0].set_value(45000)
    at.text_input[0].set_value("Yandex Go taksi")
    at.button[0].click().run()
    assert "transport" in at.success[0].value


def test_forecast_periods_for_all_users():
    for i in range(4):
        at = _app()
        at.sidebar.selectbox[0].select_index(i).run()
        at.sidebar.radio[0].set_value("Forecast").run()
        for p in ["day", "week", "month"]:
            at.radio[0].set_value(p).run()
            assert not at.exception
