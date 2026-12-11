"""Who may see which user's dashboard.

The Telegram bot opens the dashboard (Mini App) with a signed link: ?u=51&k=<signature>.
The signature is an HMAC of the user id with a key from DASHBOARD_SECRET (or, if that is
empty, BOT_TOKEN), so a user cannot change the id to see someone else's money. bot/bot.py
signs with the same rule.

- signed link   -> that user only, no user picker
- public (through the ngrok tunnel) without a valid link -> nothing, "open it from the bot"
- localhost     -> the user picker (the team's demo on the laptop)
"""
import hashlib
import hmac
import os

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def _key() -> bytes | None:
    secret = os.getenv("DASHBOARD_SECRET") or os.getenv("BOT_TOKEN") or ""
    return hashlib.sha256(f"spendwise-dashboard:{secret}".encode()).digest() if secret else None


def sign(user_id: int) -> str | None:
    key = _key()
    return hmac.new(key, str(user_id).encode(), hashlib.sha256).hexdigest()[:32] if key else None


def signed_user(u: str | None, k: str | None) -> int | None:
    """The user id from a valid signed link, else None."""
    if not u or not k or not u.isdigit():
        return None
    good = sign(int(u))
    return int(u) if good and hmac.compare_digest(good, k) else None


def is_local(headers) -> bool:
    """Opened on this computer (not through the tunnel or the network)."""
    host = (headers.get("Host") or "localhost").rsplit(":", 1)[0].lower()
    return host in LOCAL_HOSTS and not headers.get("X-Forwarded-For")
