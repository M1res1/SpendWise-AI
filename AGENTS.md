# AGENTS.md: working notes for AI coding agents

SpendWise-AI is the Team 39 project for the IUT course SOC4040 (Artificial Intelligence, Fall 2026). It tracks
expenses for users in Uzbekistan. Users type a transaction (Telegram bot or dashboard).
It parses the amount, type and date from one sentence (own rules),
auto-categorizes (fine-tuned LLM), forecasts spending (own LSTM) and warns about overspending. Graded on a live local demo, the README
("can be run by others"), honest reuse disclosure, and a GitHub history showing each member's work.

## Layout

| Path | What | Owner |
|---|---|---|
| `backend/` | FastAPI + SQLAlchemy 2 + Alembic, PostgreSQL. Layered: `api/routes` → `services` → `repositories` → `models` | Begzod |
| `backend/app/ml/` | Adapters that import the team's models from `models/` and **fall back** silently if they fail | Begzod |
| `models/categorizer/` | `categorize(text)` / `categorize_batch(texts)`: Qwen2.5-1.5B + LoRA (torch, transformers, peft) | Ulugbek |
| `models/forecast/` | `forecast(user_id, period, history)`: LSTM trained in torch, **inference is pure Python** from `lstm_weights.json` | Islom |
| `backend/app/services/entry_parser.py` | Own rules: Uzbek number words, dates and income/expense from one sentence; `parse_entries` splits a message with several transactions (va, hamda, keyin, commas). `/parse/text` | team |
| `bot/` | aiogram Telegram bot: text and voice (voice -> text via the Gapi API, `stt.py`), a thin client of `/parse/text` and `/transactions`. Replies in `texts.py` (pure functions, tested) | team |
| `frontend/` | Streamlit dashboard. `api_client.py` has `ApiClient` (real API) and `MockClient` (same methods) | Anvarjon |
| `run.py` | Stdlib launcher: `setup`, `train`, (start), `test`, `docker`, `stop` | team |
| `data/generate.py` | Synthetic dataset (stdlib only, seeded, ends 2026-11-22) → `data/users.csv`, `data/transactions.csv` | Mirsaidbek |
| `docs/` | Data sources, report sections | Rustam / all |

## Commands (repo root, Windows PowerShell; use `python`, not `python3`)

```powershell
start.bat               # ONE CLICK (user's main way): everything in Docker, GPU if found; stop.bat stops
python run.py setup     # venv/ (CUDA torch, backend, ML, bot, ruff) + frontend/venv/
python run.py train     # categorizer LoRA adapter -> models/categorizer/adapter/ (GPU, ~10 min)
python run.py           # db + dashboard:8501 + bot in Docker, backend:8000 on the host GPU; Ctrl+C stops
python run.py test      # ruff + backend/bot pytest + dashboard pytest (+ live API if up) + compose config
python run.py docker    # same as start.bat
```

CI (`.github/workflows/ci.yml`) runs `ruff check .`, `pytest -q` (backend + bot) and
`docker compose config -q`. `python run.py test` covers all of it. Run it before saying a change is done.

## Known traps (verified on this machine)

- **Voice = the Gapi API, in the bot only (user decision, 2026-12-11).** The earlier local Whisper STT
  was removed; voice now goes bot -> `POST https://console.gapi.uz/v1/transcribe` -> text -> `/parse/text`.
  No local speech model and no backend endpoint. Needs `GAPI_TOKEN` in `.env` (60 free min/day);
  without it the bot says voice is off.
- **Two venvs, never one.** `backend/requirements.txt` pins `fastapi==0.115.6`; current `streamlit`
  pulls a newer `starlette` and breaks the backend's import (`DEFAULT_EXCLUDED_CONTENT_TYPES`). Backend
  uses `venv/` at the root (also for the ML extras), the dashboard uses `frontend/venv/`. Both are
  gitignored, and ruff skips them.
- **Port 5432 is taken** by a native Windows PostgreSQL here. The local `.env` sets `POSTGRES_PORT=5433`.
  Host-side tools must use `localhost:5433`. `localhost:5432` is a *different* database.
- `.env` holds secrets (DB password, `BOT_TOKEN`). Do not print, commit or send it anywhere. Edit
  `.env.example` for documented settings. `BOT_TOKEN` is used by the `bot` service.
- The Postgres volume keeps the password it was created with. After changing it, use `docker compose down -v`.
- **The Docker backend image has CUDA PyTorch** (~2.5 GB layer, built once; your link is ~0.9 MB/s, so a rebuild
  of that layer takes ~45 min). Do not touch the torch `RUN` line or `backend/requirements*.txt` casually: that
  invalidates the cache. `docker-compose.gpu.yml` gives it the GPU (start.bat adds it when `nvidia-smi`
  works). It mounts `./models` (adapter) and `~/.cache/huggingface` as `/hf-cache` (the Qwen base model is
  already there). On the first start `app/bootstrap.py` loads the demo data when the DB is empty.
  `GET /health` reports `categorizer: llm|keywords` and `forecaster: lstm|baseline`.
- `.dockerignore` files must use `**/__pycache__` (recursive). Otherwise every pytest run changes the build
  context, and compose ends up running stale images. A code-only change rebuilds in ~20 s (torch layers stay cached).
- Income gets category `transfer` (if the model says so) or `other` (`categorizer.categorize_tx`): the model
  was trained on expenses.
- The adapter `models/categorizer/adapter/` is not in git. Without it the categorizer silently falls back to keywords.
- In `python run.py` (hybrid) mode the containers reach the host backend at `host.docker.internal:8000`. run.py sets
  `SPENDWISE_API_URL` for compose, and uvicorn listens on 0.0.0.0 for this reason.
- GPU memory (8 GB): Qwen 1.5B fp16 takes ~3 GB. Training the adapter needs the whole GPU, so stop the
  backend while you train.
- **Telegram Mini App** = the Streamlit dashboard via the `ngrok` service (runs only if `NGROK_AUTHTOKEN` is in
  `.env`, otherwise it exits 0). The bot asks `http://ngrok:4040/api/tunnels` for the https address (or uses
  `DASHBOARD_URL`), sets the menu button per chat with a signed link `?u=<id>&k=<hmac>`, and re-sets it at every start in case
  the address changed. `frontend/auth.py` checks it (key from `DASHBOARD_SECRET`, else `BOT_TOKEN`; the
  bot's `sign()` must match). Signed: that user only, no picker. Public without one: nothing. Localhost: the
  picker. Keep Streamlit's agent API off (`enableAgentApi`).
- Only one process may poll a Telegram token. `TelegramConflictError` means another copy of the bot is running.
- `/parse/text` only returns a draft and saves nothing. Clients then `POST /transactions`. The bot saves straight
  away (`/undo` deletes). The dashboard pre-fills its form for the user to confirm.
- Forecasts and alerts treat the user's **last transaction date** as "today" (demo data: 2026-11-22). `as_of` overrides it.
- `seed.py` deletes all users, transactions and predictions before loading. Never point it at a database with real data.
- `backend/tests/conftest.py` sets `DATABASE_URL` (SQLite) and an empty `MODELS_DIR` *before* importing
  the app, so the tests always exercise the fallbacks. Keep that order.

## Conventions

- Layering: routes do no SQL and hold no rules. Services raise `NotFoundError` / `ValidationError` from
  `app/core/exceptions.py` (mapped to 404/422 in `main.py`) and never import FastAPI. All SQL lives in `repositories/`.
- Schema changes need a new Alembic revision in `backend/alembic/versions/`. Do not edit `0001_initial.py`.
- The 9 categories are fixed: `food transport bills shopping health education entertainment transfer other`
  (`app/core/config.py: CATEGORY_NAMES`, `models/categorizer/data/labels.json`). Changing them touches the model,
  the migration seed, the frontend and the docs.
- Parser changes: add cases to `backend/tests/test_entry_parser.py`. Typed text may use digits or
  number words, mixed case, and dropped apostrophes (`on besh`).
- ML contracts the backend relies on: `categorize_batch(list[str]) -> list[str]` (should raise on error, so
  the API falls back), and `forecast(user_id, period, history=[(date, float)]*120)` returning a float or
  `{"predicted_amount", "daily", "model"}`.
  Keep `models/forecast/forecast.py` free of numpy/torch.
- Amounts are UZS, dates are `YYYY-MM-DD`. Descriptions mix Uzbek (Latin) and Russian (Cyrillic). Keep files UTF-8.
- Ruff: line length 100, rules `E4 E7 E9 F`. Keep the style plain and short, like the existing code. Comments explain *why*.
- Never commit datasets, weights (`*.pt`, `*.safetensors`, `adapter/`) or CSVs (see `.gitignore`).
- Work goes through pull requests to `main`, one branch per member or feature. Commit only when asked.
- Write docs in short, plain English. Whenever you reuse a model, dataset, tool or code, say so, including AI
  assistance (course rule: "Reuse must be stated").
