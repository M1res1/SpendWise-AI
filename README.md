# SpendWise-AI

SpendWise - AI expense tracking and forecasting (Team 39, SOC4040).

Users record their spending (Payme, Click, Korzinka, Yandex Go, kommunal...). SpendWise
then:

- **categorizes** each transaction automatically with a fine-tuned LLM
  (Qwen2.5-1.5B + LoRA), from Uzbek or Russian descriptions;
- **shows** spending by category and history;
- **forecasts** spending for the next day, week and month (LSTM);
- **warns** the user when the forecast is above their monthly income.

## How it fits together

```
 UI (Telegram bot / Streamlit)          frontend/
            |  HTTP (JSON)
            v
 Backend API  (FastAPI)                 backend/
   |-- categorize(text)  ------------>  models/categorizer/   (fine-tuned LLM)
   |-- forecast(user_id, period) ---->  models/forecast/      (LSTM)
            |
            v
 PostgreSQL  (users, categories, transactions, predictions)
```

The backend is a layered monolith (routes -> services -> repositories -> models).
See [backend/README.md](backend/README.md) for the architecture, database tables, full
API reference and how to plug in the models.

## Repository layout

| Folder | What |
|---|---|
| `backend/` | FastAPI app, Alembic migrations, tests |
| `data/` | `generate.py` makes the synthetic dataset (CSV files are not in git) |
| `models/categorizer/` | `categorize(text)` (Qwen2.5-1.5B + LoRA): data prep, training, evaluation, model comparison; weights are stored outside git. See [its README](models/categorizer/README.md) |
| `models/forecast/` | `forecast(user_id, period)` module; weights are stored outside git |
| `frontend/` | UI (bot or dashboard) |
| `docs/` | data sources, report sections |

## Run it

### With Docker

```bash
cp .env.example .env
docker compose up --build
```

The API runs at http://localhost:8000. Swagger docs are at http://localhost:8000/docs.
Database migrations run automatically on start.

### Load the demo data (50 users)

```bash
python3 data/generate.py
```

```bash
cd backend && DATABASE_URL=postgresql://spendwise:change-me@localhost:5432/spendwise python -m app.seed ../data
```

Use the password from your `.env`. The command needs the backend requirements
installed locally; see [backend/README.md](backend/README.md#run) for running without
Docker.

### Train the categorizer

Needs an NVIDIA GPU. Full steps and results: [models/categorizer/README.md](models/categorizer/README.md).

```bash
python data/generate.py && python data/make_labeling_sample.py
python models/categorizer/prepare_data.py
python models/categorizer/train.py
python models/categorizer/evaluate.py
```

Fine-tuned Qwen2.5-1.5B + LoRA: 99.5% accuracy on the test set and 77.8% on a hard hand-written
set (new merchants, typos), against 49.4% for the best classic baseline.

### Tests and lint

```bash
pip install -r backend/requirements.txt ruff
```

```bash
ruff check . && pytest -q
```

Tests use SQLite, so no database is needed. CI (GitHub Actions) runs both on every
pull request.

## Main API endpoints

| Method | Path | |
|---|---|---|
| POST | `/users` | create a user with a monthly income |
| POST | `/transactions` | add a transaction; the category is picked automatically if missing |
| GET | `/transactions?user_id=&from=&to=` | history |
| GET | `/stats/by-category?user_id=` | spending per category (pie chart) |
| GET | `/forecast?user_id=&period=day\|week\|month` | predicted spending |
| GET | `/alerts?user_id=` | overspending warnings |

## Data

The synthetic dataset is described in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md):
about 50 users with 6-12 months each, amounts in UZS, nine categories (food,
transport, bills, shopping, health, education, entertainment, transfer, other).

## Team 39

| Member | Role |
|---|---|
| Ulugbek | Team lead, LLM fine-tuning (categorizer) |
| Bekzod | Backend + database (FastAPI, PostgreSQL) |
| Islom | Spending forecasting (LSTM) |
| Mirsaidbek | DevOps + data collection |
| Rustam | Data labeling, testing, report |
| Anvarjon | UI (bot / dashboard) + slides |

All changes go through pull requests to `main`.
