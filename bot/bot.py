"""
SpendWise Telegram bot: type a transaction, the bot saves it.

    text -> backend POST /parse/text (our parser + categorizer) -> POST /transactions
    -> "Hisobotga qo'shildi ✅"

Based on the team's earlier aiogram bot (its reply layout). The parsing now runs in the
backend with our own rules, so the bot, the dashboard and the API read text the same way.

Env:
  BOT_TOKEN          Telegram bot token (from @BotFather)
  SPENDWISE_API_URL  backend URL (default http://localhost:8000)
  BOT_DATA_DIR       where the chat -> user links are kept (default ./bot_data)

Run: python bot/bot.py   (or with Docker: docker compose up bot)
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
from datetime import date, timedelta
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup,
                           MenuButtonWebApp, Message, WebAppInfo)

import stt
import texts
from api import Api

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("spendwise.bot")

API = Api(os.getenv("SPENDWISE_API_URL", "http://localhost:8000"))
DATA_DIR = Path(os.getenv("BOT_DATA_DIR", "bot_data"))
LINKS_FILE = DATA_DIR / "links.json"
# Telegram Mini App = the Streamlit dashboard. Telegram opens only https addresses, so it
# needs DASHBOARD_URL, or the ngrok container (docker-compose.yml) whose address we ask for.
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "").strip()
NGROK_API = os.getenv("NGROK_API", "").strip()

dp = Dispatcher()
last_tx: dict[int, list[int]] = {}  # chat id -> ids its last message added (for /undo)


# ---- chat -> SpendWise user, kept in a small JSON file so it survives restarts ----
def _links() -> dict[str, int]:
    try:
        return json.loads(LINKS_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def user_of(chat_id: int) -> int | None:
    return _links().get(str(chat_id))


def link(chat_id: int, user_id: int) -> None:
    links = _links()
    links[str(chat_id)] = user_id
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LINKS_FILE.write_text(json.dumps(links), encoding="utf-8")


def _status(exc: Exception) -> int | None:
    return exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None


# ---- the dashboard as a Telegram Mini App ----
async def dashboard_url(user_id: int | None = None) -> str | None:
    """The dashboard's public https address (opened on this user), or None if there is none."""
    base = DASHBOARD_URL
    if not base and NGROK_API:
        try:
            async with httpx.AsyncClient(timeout=3) as http:
                tunnels = (await http.get(f"{NGROK_API}/api/tunnels")).json()["tunnels"]
            base = next((t["public_url"] for t in tunnels
                         if t["public_url"].startswith("https://")), "")
        except (httpx.HTTPError, KeyError, ValueError):
            base = ""  # ngrok is off or still starting
    if not base.startswith("https://"):
        return None
    base = base.rstrip("/")
    return f"{base}/?u={user_id}&k={sign(user_id)}" if user_id else base


def sign(user_id: int) -> str:
    """The link's signature, so a user cannot change the id to open someone else's data.
    Same rule as frontend/auth.py: HMAC of the id, key from DASHBOARD_SECRET or BOT_TOKEN."""
    secret = os.getenv("DASHBOARD_SECRET") or os.getenv("BOT_TOKEN") or ""
    key = hashlib.sha256(f"spendwise-dashboard:{secret}".encode()).digest()
    return hmac.new(key, str(user_id).encode(), hashlib.sha256).hexdigest()[:32]


async def set_menu_button(bot: Bot, chat_id: int | None, user_id: int | None) -> str | None:
    """Put a "📊 Dashboard" button next to the message box (one chat, or the default)."""
    url = await dashboard_url(user_id)
    if url:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonWebApp(
            text=texts.DASHBOARD_BUTTON, web_app=WebAppInfo(url=url)))
    return url


async def offer_dashboard(message: Message, bot: Bot, user_id: int | None) -> bool:
    try:
        url = await set_menu_button(bot, message.chat.id, user_id)
    except TelegramAPIError:
        log.exception("could not set the Mini App button")
        url = None
    if url is None:
        return False
    button = InlineKeyboardButton(text=texts.DASHBOARD_BUTTON, web_app=WebAppInfo(url=url))
    await message.answer(texts.DASHBOARD,
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))
    return True


async def refresh_menu_buttons(bot: Bot) -> None:
    """At start: point the buttons at the current address (a free ngrok address changes
    on every start). ngrok may still be starting, so try for about two minutes."""
    for _ in range(24):
        try:
            url = await set_menu_button(bot, None, None)
        except TelegramAPIError:
            log.exception("could not set the Mini App button")
            return
        if url:
            for chat_id, user_id in _links().items():
                try:
                    await set_menu_button(bot, int(chat_id), user_id)
                except TelegramAPIError:
                    pass  # the user blocked the bot, etc.
            log.info("Mini App (dashboard): %s", url)
            return
        await asyncio.sleep(5)
    log.info("Mini App off: no https dashboard address (set NGROK_AUTHTOKEN in .env)")


# ---- commands ----
@dp.message(CommandStart())
@dp.message(Command("help"))
async def start(message: Message) -> None:
    user_id = user_of(message.chat.id)
    await message.answer(texts.start({"id": user_id} if user_id else None, voice=stt.enabled()),
                         parse_mode="HTML")


@dp.message(Command("user"))
async def choose_user(message: Message, command: CommandObject, bot: Bot) -> None:
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Masalan: /user 7  (demo foydalanuvchilar: 1–50)")
        return
    try:
        user = await API.get_user(int(command.args))
    except httpx.HTTPError as exc:
        await message.answer("Bunday foydalanuvchi yo'q." if _status(exc) == 404 else texts.API_DOWN)
        return
    link(message.chat.id, user["id"])
    await message.answer(texts.linked(user))
    await offer_dashboard(message, bot, user["id"])


@dp.message(Command("new"))
async def new_user(message: Message, command: CommandObject, bot: Bot) -> None:
    raw = (command.args or "").replace(" ", "")
    if not raw.isdigit():
        await message.answer("Oylik daromadingizni so'mda yozing, masalan: /new 5000000")
        return
    name = message.from_user.full_name if message.from_user else None
    try:
        user = await API.create_user(name or "Telegram user", float(raw))
    except httpx.HTTPError:
        await message.answer(texts.API_DOWN)
        return
    link(message.chat.id, user["id"])
    await message.answer(texts.linked(user))
    await offer_dashboard(message, bot, user["id"])


@dp.message(Command("dashboard"))
async def dashboard(message: Message, bot: Bot) -> None:
    if not await offer_dashboard(message, bot, user_of(message.chat.id)):
        await message.answer(texts.DASHBOARD_OFF)


@dp.message(Command("undo"))
async def undo(message: Message) -> None:
    tx_ids = last_tx.pop(message.chat.id, None)
    if not tx_ids:
        await message.answer(texts.NOTHING_TO_UNDO)
        return
    try:
        for tx_id in tx_ids:
            await API.delete_transaction(tx_id)
    except httpx.HTTPError:
        await message.answer(texts.API_DOWN)
        return
    await message.answer(texts.undone(len(tx_ids)))


@dp.message(Command("stats"))
async def stats(message: Message) -> None:
    user_id = user_of(message.chat.id)
    if user_id is None:
        await message.answer(texts.NEED_USER)
        return
    try:
        end = date.fromisoformat(await API.last_date(user_id) or date.today().isoformat())
        start_ = end - timedelta(days=29)
        data = await API.stats(user_id, start_.isoformat(), end.isoformat())
    except httpx.HTTPError:
        await message.answer(texts.API_DOWN)
        return
    await message.answer(texts.stats(data, start_.isoformat(), end.isoformat()))


@dp.message(Command("forecast"))
async def forecast(message: Message) -> None:
    user_id = user_of(message.chat.id)
    if user_id is None:
        await message.answer(texts.NEED_USER)
        return
    try:
        await message.answer(texts.forecast(await API.forecast(user_id)))
    except httpx.HTTPError:
        await message.answer(texts.API_DOWN)


@dp.message(Command("alerts"))
async def alerts(message: Message) -> None:
    user_id = user_of(message.chat.id)
    if user_id is None:
        await message.answer(texts.NEED_USER)
        return
    try:
        await message.answer(texts.alerts(await API.alerts(user_id)))
    except httpx.HTTPError:
        await message.answer(texts.API_DOWN)


# ---- transactions (text) ----
async def _save(message: Message, user_id: int, draft: dict) -> None:
    """Save every transaction in the message ("taksiga 40 ming va tushlikka 60 ming" -> 2)."""
    items = draft.get("items") or [draft]
    good = [d for d in items if d["ok"]]
    if not good:
        await message.answer(texts.not_understood(draft))
        return
    txs = [await API.add_transaction(user_id, d) for d in good]
    last_tx[message.chat.id] = [tx["id"] for tx in txs]
    await message.answer(texts.saved(txs[0]) if len(txs) == 1 else texts.saved_many(txs))
    for bad in items:
        if not bad["ok"]:  # e.g. "10 dollar va 50 ming so'm": the dollars are not saved
            await message.answer(f"«{bad['text']}» saqlanmadi: {bad['message']}")


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(message: Message) -> None:
    user_id = user_of(message.chat.id)
    if user_id is None:
        await message.answer(texts.NEED_USER)
        return
    try:
        await _save(message, user_id, await API.parse_text(message.text, user_id))
    except httpx.HTTPError:
        log.exception("text failed")
        await message.answer(texts.API_DOWN)


MAX_VOICE_SECONDS = 60


@dp.message(F.voice)
async def on_voice(message: Message) -> None:
    """Voice -> text (Gapi) -> the same parser and saving as a typed message."""
    user_id = user_of(message.chat.id)
    if user_id is None:
        await message.answer(texts.NEED_USER)
        return
    if not stt.enabled():
        await message.answer(texts.VOICE_OFF)
        return
    if (message.voice.duration or 0) > MAX_VOICE_SECONDS:
        await message.answer(texts.VOICE_TOO_LONG)
        return
    await message.bot.send_chat_action(message.chat.id, "typing")
    try:
        audio = await message.bot.download(message.voice)
        heard = await stt.transcribe(audio.read())
    except (stt.SpeechError, TelegramAPIError):
        log.exception("voice failed")
        await message.answer(texts.VOICE_FAILED)
        return
    if not heard:
        await message.answer(texts.NO_SPEECH)
        return
    await message.answer(texts.heard(heard))
    try:
        await _save(message, user_id, await API.parse_text(heard[:500], user_id))
    except httpx.HTTPError:
        log.exception("voice parse failed")
        await message.answer(texts.API_DOWN)


@dp.message()
async def other(message: Message) -> None:
    # photos, stickers, unknown commands: the bot reads text and voice only
    await message.answer(texts.TEXT_ONLY)


async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    if not token:
        log.warning("BOT_TOKEN is not set (put it in .env): the Telegram bot is off")
        return  # exit 0, so Docker does not restart it
    bot = Bot(token=token)
    me = await bot.get_me()
    # the "/" menu in Telegram, with a short description of each command
    await bot.set_my_commands(
        [BotCommand(command=c, description=d) for c, d in texts.COMMANDS])
    log.info("bot @%s started, API %s", me.username, API.http.base_url)
    menu = asyncio.create_task(refresh_menu_buttons(bot))
    try:
        await dp.start_polling(bot)
    finally:
        menu.cancel()


if __name__ == "__main__":
    asyncio.run(main())
