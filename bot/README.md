# SpendWise Telegram bot

Write a transaction in one sentence, for example
*"O'n ikkinchi mayda o'ttiz ming so'mga ovqatlandim"*, and the bot answers
(the bot reads text messages only):

```
Hisobotga qo'shildi ✅

Chiqim:
Sana: 12.05.2026

Summa: UZS 30 000
Kategoriya: 🍽️ Oziq-ovqat
Izoh: O'n ikkinchi mayda o'ttiz ming so'mga ovqatlandim
```

| Command | What it does |
|---|---|
| `/start`, `/help` | welcome message with examples and the command list |
| `/user 7` | use demo user 7 (the demo dataset has users 1–50) |
| `/new 5000000` | create your own account with this monthly income |
| `/stats` | spending by category, last 30 days |
| `/forecast` | next-30-days forecast (LSTM) against income |
| `/alerts` | overspending warnings |
| `/dashboard` | open the dashboard inside Telegram (Mini App, needs `NGROK_AUTHTOKEN`) |
| `/undo` | delete the last transaction the bot added |

The bot is a thin client. The parser and the categorizer run in the backend
(`POST /parse/text`, then `POST /transactions`), so the bot, the dashboard and the API use the
same models.

## Run

`python run.py` from the repo root starts it in Docker when `BOT_TOKEN` is set in `.env`.
To run it on its own:

```bash
pip install -r bot/requirements.txt
BOT_TOKEN=... SPENDWISE_API_URL=http://localhost:8000 python bot/bot.py
```

Only one program can poll a bot token at a time. If you get `TelegramConflictError`,
stop the other copy of the bot.

| File | What |
|---|---|
| `bot.py` | aiogram handlers. Each chat is linked to a SpendWise user (`bot_data/links.json`) |
| `api.py` | async client for the backend |
| `texts.py` | all replies (Uzbek), pure functions, tested in `test_texts.py` |
