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


def _by_label(widgets, label):
    return next(w for w in widgets if w.label == label)


def test_add_transaction_auto_category(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    at = _app()
    at.sidebar.radio[0].set_value("Add transaction").run()
    _by_label(at.number_input, "Amount (UZS)").set_value(45000)
    _by_label(at.text_input, "Description").set_value("Yandex Go taksi")
    _by_label(at.button, "Save transaction").click().run()
    assert "transport" in at.success[-1].value


def test_one_sentence_fills_the_form(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    at = _app()
    at.sidebar.radio[0].set_value("Add transaction").run()
    _by_label(at.text_input, "Type one sentence").set_value("Korzinka 55000")
    _by_label(at.button, "Read it").click().run()
    assert not at.exception
    assert _by_label(at.number_input, "Amount (UZS)").value == 55000
    assert _by_label(at.text_input, "Description").value == "Korzinka 55000"
    _by_label(at.button, "Save transaction").click().run()
    assert "55 000 UZS" in at.success[-1].value and "food" in at.success[-1].value


def test_one_message_with_two_transactions(monkeypatch):
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    at = _app()
    at.sidebar.radio[0].set_value("Add transaction").run()
    _by_label(at.text_input, "Type one sentence").set_value("Yandex taksi 40000 va Korzinka 60000")
    _by_label(at.button, "Read it").click().run()
    assert not at.exception
    assert "2 transactions" in at.success[0].value
    _by_label(at.button, "Save all 2").click().run()
    assert not at.exception
    out = at.success[0].value
    assert "Saved 2 transactions" in out and "(transport)" in out and "(food)" in out


def test_signed_link_shows_only_that_user(monkeypatch):
    # the Telegram Mini App opens .../?u=3&k=<signature>
    monkeypatch.delenv("SPENDWISE_API_URL", raising=False)
    monkeypatch.setenv("BOT_TOKEN", "123:test")
    import auth
    at = AppTest.from_file("app.py", default_timeout=60)
    at.query_params["u"], at.query_params["k"] = "3", auth.sign(3)
    at.run()
    assert not at.exception
    assert not at.sidebar.selectbox and not at.sidebar.number_input   # no user picker
    assert "Dilnoza" in at.sidebar.markdown[0].value


def test_who_may_see_what(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "123:test")
    import auth
    assert auth.signed_user("3", auth.sign(3)) == 3
    assert auth.signed_user("4", auth.sign(3)) is None        # someone changed the id
    assert auth.signed_user("3", None) is None
    monkeypatch.delenv("BOT_TOKEN")
    monkeypatch.delenv("DASHBOARD_SECRET", raising=False)
    assert auth.signed_user("3", "anything") is None           # no secret: no links at all
    assert auth.is_local({"Host": "localhost:8501"})
    assert not auth.is_local({"Host": "abc.ngrok-free.dev"})
    assert not auth.is_local({"Host": "localhost:8501", "X-Forwarded-For": "1.2.3.4"})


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
