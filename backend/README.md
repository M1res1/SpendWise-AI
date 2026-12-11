# SpendWise backend (FastAPI + PostgreSQL)

Swagger docs: **http://localhost:8000/docs** (ReDoc: `/redoc`).

## Run

With Docker (from the repo root): `docker compose up --build` - migrations run automatically.

Without Docker:

```bash
cd backend
python -m venv ../venv                        # venv/ lives at the repo root
source ../venv/bin/activate                   # Windows PowerShell: ..\venv\Scripts\Activate.ps1
pip install -r requirements.txt
export DATABASE_URL=postgresql://spendwise:spendwise@localhost:5432/spendwise
alembic upgrade head                          # create tables + the 9 categories
python ../data/generate.py --out ../data      # synthetic dataset (not in git)
python -m app.seed ../data                    # load 50 demo users (keeps their ids)
uvicorn app.main:app --reload
```

Tests (from the repo root): `pytest -q` - uses SQLite, no Postgres needed.

## Architecture: layered modular monolith

One deployable app, split into layers. Each layer only calls the one below it.
Same idea as Laravel's Controller -> Service -> Repository -> Eloquent Model.

```
HTTP request
   |
api/routes/*        controllers: parse query/body, call a service, return a schema
   |
services/*          business logic (auto-category, forecast, alert rules)
   |         \
repositories/*    ml/*              data access (all SQL)  |  adapters to the team's models
   |               |
models/*        models/categorizer, models/forecast  (Ulugbek's / Islom's code)
   |
PostgreSQL (schema managed by Alembic)
```

| Folder | Laravel equivalent | What lives there |
|---|---|---|
| `app/api/routes/` | `Http/Controllers` + `routes/api.php` | one file per resource; no SQL, no rules |
| `app/schemas/` | Form Requests + API Resources | Pydantic request validation and response shapes |
| `app/services/` | Services | `UserService`, `TransactionService`, `StatsService`, `ForecastService`, `AlertService` |
| `app/repositories/` | Repositories | every database query |
| `app/models/` | Eloquent models | one table per file |
| `app/ml/` | (integration layer) | loads `categorize()` / `forecast()`, falls back if missing |
| `app/core/` | `config/`, exception handler | settings, DB engine, domain errors |
| `alembic/` | `database/migrations` | schema migrations |
| `app/seed.py` | Seeders | loads the CSV dataset |

Services raise `NotFoundError` / `ValidationError` (from `app/core/exceptions.py`);
`app/main.py` maps them to 404 / 422, so services do not depend on FastAPI.

## Database

| Table | Columns |
|---|---|
| `users` | id, name, monthly_income, created_at |
| `categories` | id, name (food, transport, bills, shopping, health, education, entertainment, transfer, other) |
| `transactions` | id, user_id -> users, date, amount, type (expense/income), description, category_id -> categories, category_source (user/model/dataset), created_at |
| `predictions` | id, user_id -> users, period, start_date, end_date, predicted_amount, model_name, created_at |

Index on `transactions(user_id, date)`: every endpoint filters by user and date range.

## API (for the UI)

All amounts are UZS, dates `YYYY-MM-DD`.

| Method | Path | Notes |
|---|---|---|
| POST | `/users` | `{"name": "Aziz", "monthly_income": 5500000}` |
| GET | `/users/{id}` | |
| POST | `/transactions` | `{"user_id": 1, "amount": 55000, "description": "Korzinka", "date": "2026-11-20", "type": "expense"}`. Leave out `category` and the model picks it. |
| GET | `/transactions?user_id=1&from=2026-11-01&to=2026-11-30` | also `type`, `limit`, `offset`; newest first; returns `{total, items}` |
| DELETE | `/transactions/{id}` | |
| GET | `/stats/by-category?user_id=1&from=&to=` | expenses per category with `share` (for the pie chart) |
| GET | `/forecast?user_id=1&period=day\|week\|month` | `predicted_amount`, `daily` (forecast line) and `history` (last 30 real days) |
| GET | `/alerts?user_id=1` | list of `{type, severity, message, ...}`; empty list = no warnings |
| GET | `/categories` | |
| GET | `/health` | also shows which models are active |

Forecasts and alerts use the user's **last transaction date** as "today" (the demo
dataset ends on 2026-11-22). Pass `as_of=YYYY-MM-DD` to override.

Alert types: `overspending` (next-30-days forecast above income, or above 90%),
`income_pace` (this month already above income or on pace for it),
`category_spike` (a category at more than 2x its usual 30-day spending).

## Plugging in the ML models

Put the code in the repo's `models/` folder (weights stay out of git):

- **Ulugbek** - `models/categorizer/categorize.py` with `categorize(text: str) -> str`
  returning one of the 9 category names.
- **Islom** - `models/forecast/forecast.py` with either
  `forecast(user_id, period)` or `forecast(user_id, period, history)`.
  `history` is 120 `(date, total_expense)` pairs from the database, oldest first,
  so the function does not need its own data. Return a number, or
  `{"predicted_amount": float, "daily": [float, ...], "model": "lstm"}`.

Nothing else changes. If a module is missing or raises, the API logs a warning and
uses the fallback (keyword rules / 30-day average). `GET /health` shows which one is
active. Other module paths can be set with `CATEGORIZER_MODULE` / `FORECAST_MODULE`.

### Turning on the LLM categorizer

1. Put Ulugbek's `adapter/` folder (sent separately, not in git) at
   `models/categorizer/adapter/`, or point `SPENDWISE_ADAPTER` to it.
2. Install the extra libraries into the backend venv:
   `pip install -r requirements-ml.txt`
   (NVIDIA GPU: install CUDA torch first, see the file).
3. Start the API as usual. It loads the model in the background at startup:
   the first time it downloads `Qwen/Qwen2.5-1.5B-Instruct` (~3 GB, needs internet),
   then loading takes 10-20 s. Watch the log for `categorizer ready`.
4. `GET /health` shows `"categorizer": "llm"`. A `POST /transactions` without
   `category` and with `"description": "Korzinka non sut"` returns `food`.

It runs on an NVIDIA GPU, an Apple Silicon GPU (MPS) or the CPU, in float16 on GPUs
(~3 GB of memory). The Docker image includes PyTorch, and `docker-compose.gpu.yml` gives it
the GPU. Set `WARMUP_MODELS=0` to skip the startup loading.
