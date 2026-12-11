"""The Mini App link (no Telegram, no network)."""
import asyncio
import importlib.util
from pathlib import Path

import bot


def test_dashboard_link_is_signed_for_the_chats_user(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "123:test")
    monkeypatch.setattr(bot, "DASHBOARD_URL", "https://demo.ngrok-free.app/")
    url = asyncio.run(bot.dashboard_url(7))
    assert url == f"https://demo.ngrok-free.app/?u=7&k={bot.sign(7)}"
    assert bot.sign(7) != bot.sign(8)
    assert asyncio.run(bot.dashboard_url()) == "https://demo.ngrok-free.app"


def test_the_dashboard_accepts_the_bots_signature(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "123:test")
    path = Path(__file__).resolve().parents[1] / "frontend" / "auth.py"
    spec = importlib.util.spec_from_file_location("dashboard_auth", path)
    auth = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(auth)
    assert auth.signed_user("7", bot.sign(7)) == 7
    assert auth.signed_user("8", bot.sign(7)) is None   # changed id -> refused


def test_no_mini_app_without_https(monkeypatch):
    # Telegram refuses http://localhost, and with ngrok off there is no address
    monkeypatch.setattr(bot, "DASHBOARD_URL", "http://localhost:8501")
    monkeypatch.setattr(bot, "NGROK_API", "")
    assert asyncio.run(bot.dashboard_url(7)) is None
    monkeypatch.setattr(bot, "DASHBOARD_URL", "")
    monkeypatch.setattr(bot, "NGROK_API", "http://127.0.0.1:9")  # nothing listens there
    assert asyncio.run(bot.dashboard_url(7)) is None
