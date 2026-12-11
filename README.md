# SpendWise-AI

AI expense tracking and forecasting for people in Uzbekistan.
Team 39, SOC4040 Artificial Intelligence (IUT, Fall 2026).

You write a transaction the way you would say it, in a Telegram bot or a web dashboard:

> *kecha taksiga 40 ming va tushlikka 60 ming*

SpendWise turns it into two transactions (40 000 UZS taxi and 60 000 UZS lunch, both dated
yesterday), puts each in a category, and keeps a running picture of your money: where it goes,
how much you will probably spend next month, and when you are about to spend more than you earn.

## Contents

- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [The AI parts](#the-ai-parts)
- [Run it](#run-it)
- [Using it](#using-it)
- [Repository layout](#repository-layout)
- [API](#api)
- [Tests](#tests)
- [Data](#data)
- [Results](#results)
- [Reused work](#reused-work)
- [Team](#team)
- [Fine-tuning the categorizer](#fine-tuning-the-categorizer)

## What it does

| Step | How |
|---|---|
| **Read** one sentence in Uzbek | Our own rule parser finds the amount (digits or number words), income or expense, and the date. One message can hold several transactions. |
| **Categorize** each transaction | A fine-tuned LLM (Qwen2.5-1.5B + LoRA) picks one of 9 categories from Uzbek, Russian or mixed text. |
| **Show** the spending | Dashboard: totals, spending by category, monthly spending against income, full history with filters and CSV export. |
| **Forecast** the next day, week and month | Our own LSTM, trained on daily spending. |
| **Warn** about overspending | Alerts when the forecast or this month's pace is above the monthly income, or a category suddenly grows. |

The 9 categories: food, transport, bills, shopping, health, education, entertainment, transfer, other.
All amounts are in UZS.

## How it works

```
 Telegram bot (bot/)                  Streamlit dashboard (frontend/)
            \                                  /
             \------------ HTTP (JSON) -------/
                              |
                              v
 Backend API  (FastAPI, backend/)
   |-- parse_entries(text) ------->  backend/app/services/entry_parser.py  (our rules)
   |-- categorize_batch(texts) --->  models/categorizer/                   (fine-tuned LLM)
   |-- forecast(user, period) ---->  models/forecast/                      (LSTM)
   |-- alerts -------------------->  backend/app/services/alert_service.py
                              |
                              v
 PostgreSQL  (users, categories, transactions, predictions)
```

- The **backend** is a layered FastAPI app: routes → services → repositories → SQLAlchemy models,
  with Alembic migrations. Details: [backend/README.md](backend/README.md).
- The **models** live in `models/` and are loaded by small adapters in `backend/app/ml/`. If a
  model cannot be loaded, the API keeps working with a simple fallback (keyword rules for
  categories, a 30-day average for forecasts). `GET /health` shows which one is active.
- The **bot** and the **dashboard** are thin clients of the same API, so they read text,
  categorize and forecast the same way.
- Everything runs in **Docker** (database, backend, dashboard, bot, and an optional ngrok tunnel).
  The backend uses the NVIDIA GPU when there is one.

## The AI parts

### 1. Sentence parser (own rules)

`backend/app/services/entry_parser.py` reads typed Uzbek, with no model and no external library:

- **Amounts** as digits (`40 000`, `40,000`, `1,5 mln`) or number words with Uzbek suffixes
  (`qirq ming`, `ikki yuz ellik mingga`, `bir yarim million`). Counts (`uchta non`) and years are
  not taken as money. Only so'm is accepted; dollars or rubles get a clear message.
- **Dates**: `bugun`, `kecha`, `o'tgan kuni`, `12 mayda`, `12.05`, `12.05.2026`. A date without a
  year that would be in the future means last year.
- **Income or expense** from the verbs and nouns (`maosh`, `oylik`, `keldi` → income;
  `to'ladim`, `sotib oldim` → expense).
- **Several transactions in one message**, split on `va`, `hamda`, `keyin`, commas and new lines.
  A part without a date or verb borrows it from the others (`akamdan 500 ming va opamdan 300 ming
  keldi` → two incomes).

It is covered by 52 tests in `backend/tests/test_entry_parser.py`.

### 2. Categorizer (fine-tuned LLM)

Qwen2.5-1.5B-Instruct, fine-tuned by us with LoRA on Uzbek and Russian transaction texts. It
reaches 99.5% accuracy on the test set and 77.8% on a hard hand-written set, where the best
classic model gets 49.4%. The full method is in
[Fine-tuning the categorizer](#fine-tuning-the-categorizer) at the end of this page.

### 3. Spending forecast (own LSTM)

`models/forecast/` has a 1-layer LSTM (hidden size 32) trained with PyTorch on every user's daily
spending. It reads the last 60 days (divided by the user's own average, so one model fits small
and big spenders) plus weekday and day-of-month features. It predicts the next 30 days at once, as
a per-day correction of the 30-day mean. The weights are exported to `lstm_weights.json` and
inference is pure Python, so the backend needs no extra libraries for it. On held-out data it beats
the 30-day-average baseline by 5% (MAE) for the week and the month.
Details: [models/forecast/README.md](models/forecast/README.md).

### 4. Alerts

`backend/app/services/alert_service.py` checks three things:

| Alert | When |
|---|---|
| Overspending | the 30-day forecast is above the monthly income (danger) or above 90% of it (warning) |
| Income pace | this month's spending is already above the income, or on pace to be |
| Category spike | a category's last 30 days are more than 2× its usual month (and at least 200 000 UZS) |

Forecasts and alerts treat the user's last transaction date as "today". The demo data ends on
2026-11-22.

## Run it

**You need** [Docker Desktop](https://www.docker.com/products/docker-desktop/). No Python is needed
to run the demo. An NVIDIA GPU is optional: it makes the categorizer about 10× faster.

1. **Once:** copy `.env.example` to `.env` and set `POSTGRES_PASSWORD`. For the Telegram bot, set
   `BOT_TOKEN` (from [@BotFather](https://t.me/BotFather)). If PostgreSQL already runs on your
   computer (port 5432 busy), also set `POSTGRES_PORT=5433`.
2. **Once:** put the categorizer adapter in `models/categorizer/adapter/`. It is not in git (about
   86 MB with the tokenizer): copy it from a teammate, or train it (see
   [Fine-tuning the categorizer](#fine-tuning-the-categorizer)). Without it the app still works and
   uses keyword rules for categories.
3. **Every time:** double-click **`start.bat`** (Windows) or run **`./start.sh`** (macOS / Linux).

The script starts Docker Desktop if needed, adds the GPU when `nvidia-smi` works, builds and starts
all services and opens http://localhost:8501. **The first start takes a while**: it downloads
PyTorch (~2.5 GB with CUDA) and the base model (Qwen2.5-1.5B, ~3 GB, kept in your Hugging Face
cache), creates the tables and loads the demo data (50 users). Later starts take seconds.

**Stop:** double-click **`stop.bat`** (or `./stop.sh`). Your data is kept. To start over with fresh
demo data: `docker compose down -v`, then start again.

No NVIDIA GPU: the categorizer runs on the CPU (about 1 s per new transaction). For a much smaller
image on such a machine, set `TORCH_INDEX=https://download.pytorch.org/whl/cpu` in `.env`.

### Dashboard inside Telegram (optional)

Telegram opens Mini Apps only from an `https` address, so an [ngrok](https://ngrok.com) tunnel gives
the dashboard a public one. Put your free token from the
[ngrok dashboard](https://dashboard.ngrok.com/get-started/your-authtoken) in `.env` as
`NGROK_AUTHTOKEN=...` and start again. The bot finds the address by itself.

The bot opens the dashboard with a **signed link** (`?u=7&k=…`): that user sees only their own data,
and changing the id breaks the signature. Opened from the internet without a valid link, the page
only says "open it from the bot". On `localhost` the user picker stays, for the demo. A free ngrok
address changes on every start (the bot updates its buttons); set `NGROK_DOMAIN` for a fixed one.

### For developers: `run.py`

`run.py` uses only the standard library. It can also run the backend outside Docker, which is
handy while changing code:

```bash
python run.py setup     # venv/ (PyTorch, backend, ML, bot, ruff) + frontend/venv/
python run.py train     # train + evaluate the categorizer adapter (GPU)
python run.py           # db, dashboard and bot in Docker, backend on this machine; Ctrl+C stops
python run.py test      # ruff + all tests (+ the live API if it is running)
python run.py docker    # same as start.bat
python run.py stop      # same as stop.bat
```

The backend and the dashboard need **separate virtual environments** (`venv/` and
`frontend/venv/`): the backend pins FastAPI 0.115 (older Starlette), and current Streamlit needs a
newer Starlette.

## Using it

| Where | What to do |
|---|---|
| Dashboard | http://localhost:8501. Pick an account, then **Add transaction → Quick entry** |
| Telegram bot | `/start`, then `/new 5000000` (your own account) or `/user 7` (demo), then write e.g. `kecha taksiga 40 ming` |
| Voice in the bot | Send a voice message ("tushlikka qirq besh ming"). It is turned into text by the [Gapi](https://gapi.uz) API and saved like a typed message. Needs `GAPI_TOKEN` in `.env` |
| Dashboard in Telegram | `/dashboard`, or the **📊 Dashboard** button next to the message box (needs ngrok) |
| API docs (Swagger) | http://localhost:8000/docs |
| Active models | http://localhost:8000/health → `categorizer: llm`, `forecaster: lstm` |

Bot commands: `/stats` (last 30 days by category), `/forecast` (next 30 days against income),
`/alerts`, `/dashboard`, `/undo` (removes what the last message added), `/new`, `/user`, `/help`.
The bot saves a transaction right away. The dashboard first fills in a form for you to check.

## Repository layout

| Path | What |
|---|---|
| `start.bat` / `start.sh`, `stop.bat` / `stop.sh` | one-click start and stop (Docker) |
| `run.py` | developer launcher: setup, train, test, backend outside Docker |
| `docker-compose.yml`, `docker-compose.gpu.yml` | services; the second file gives the backend the GPU |
| `backend/` | FastAPI app, parser, alerts, Alembic migrations, tests. See [backend/README.md](backend/README.md) |
| `bot/` | Telegram bot (aiogram). See [bot/README.md](bot/README.md) |
| `frontend/` | Streamlit dashboard, 5 screens. Runs on mock data or the API. See [frontend/README.md](frontend/README.md) |
| `models/categorizer/` | fine-tuned LLM: data preparation, training, evaluation, model comparison. See [models/categorizer/README.md](models/categorizer/README.md) |
| `models/forecast/` | LSTM: training script, exported weights, results |
| `data/` | `generate.py` makes the synthetic dataset (the CSV files are not in git) |
| `docs/` | data sources, report sections |

## API

| Method | Path | |
|---|---|---|
| POST | `/users` | create a user with a monthly income |
| GET | `/users/{id}` | one user |
| POST | `/parse/text` | one message → transaction drafts, one per transaction. Nothing is saved |
| POST | `/transactions` | add a transaction; the model picks the category if none is given |
| GET | `/transactions?user_id=&from=&to=` | history, newest first |
| DELETE | `/transactions/{id}` | remove a transaction |
| GET | `/stats/by-category?user_id=&from=&to=` | spending per category |
| GET | `/forecast?user_id=&period=day\|week\|month` | predicted spending (also saved in `predictions`) |
| GET | `/alerts?user_id=` | overspending warnings |
| GET | `/categories` | the 9 categories |
| GET | `/health` | status and which models are active |

## Tests

```bash
python run.py test
```

This runs ruff, the backend and bot tests (pytest, SQLite and fallback models, so no database or
GPU is needed), the dashboard tests (Streamlit `AppTest`, mock mode and, if the API is up, against
the real backend) and `docker compose config`. GitHub Actions runs ruff, the backend and bot tests,
and the compose check on every pull request.

## Data

The dataset is synthetic and made by the team (`data/generate.py`, seed 42): 50 users with 6–12
months of history each, realistic Uzbek merchants and payment services (Payme, Click, Korzinka,
Yandex Go, kommunal...), descriptions in Uzbek and Russian, amounts in UZS. A sample of 1,008 rows
was checked by hand and is used as the categorizer's test set. Sources and rules:
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## Results

| Part | Result |
|---|---|
| Categorizer | 99.5% test accuracy; **77.8%** on the hard hand-written set (best classic model 49.4%) |
| Forecast | LSTM beats the 30-day-average baseline: MAE −2.5% (day), −5.0% (week), −5.0% (month) |

Full tables: [models/categorizer/experiments/results/comparison.md](models/categorizer/experiments/results/comparison.md)
and [models/forecast/results/RESULTS.md](models/forecast/results/RESULTS.md).

## Reused work

| What | Source | Used for |
|---|---|---|
| Qwen2.5-1.5B-Instruct | Alibaba Qwen, Apache-2.0 | base model that we fine-tuned with LoRA |
| PyTorch, transformers, PEFT, datasets, scikit-learn | open-source libraries | training and evaluation |
| FastAPI, SQLAlchemy, Alembic, PostgreSQL, Streamlit, Plotly, aiogram | open-source libraries | backend, dashboard, bot |
| ngrok (`ngrok/ngrok` image) | tunnel service, free plan | only to open the dashboard as a Telegram Mini App |
| [Gapi](https://gapi.uz) speech-to-text API | external service, 60 free minutes a day | turns the bot's voice messages into text; not trained or hosted by us |
| Kaggle "My Expenses Data" | Kaggle | reference for columns and categories only, not used for training |
| AI coding assistants | | help with code and documentation, reviewed by the team |

Built by the team: the dataset generator, the data preparation, the fine-tuning and its
evaluation, the LSTM, the Uzbek parser, the backend, the bot and the dashboard.

## Team

| Member | Role |
|---|---|
| Ulug'bek Po'latov | Team lead, LLM fine-tuning (categorizer) |
| Begzod Olimjonov | Backend and database (FastAPI, PostgreSQL) |
| Islom Nigmatov | Spending forecast (LSTM) |
| Mirsaidbek Oblokulov | DevOps and data |
| Rustam Sanakulov | Data labeling, testing, report |
| Anvarjon Pardayev | Dashboard and slides |

## Fine-tuning the categorizer

*Ulugbek.* Code in [models/categorizer/](models/categorizer/).

### The task

Given a short transaction description, return exactly one of the 9 categories. Real descriptions
are messy: Uzbek and Russian in the same line, Cyrillic and Latin, brand names, bank-style strings
and typos:

| Description | Category |
|---|---|
| `Korzinka non sut` | food |
| `Payme Beeline` | bills |
| `Uzcard перевод Алишер` | transfer |
| `Аптека Дори-Дармон` | health |
| `OOO KORZINKA SHOP 12` | food |

A model trained only on our dataset knows only the merchants it saw. We wanted a model that already
knows brands and both languages, and then learns our 9 labels. So we fine-tuned a small pretrained
LLM instead of training a classifier from zero.

### Why Qwen2.5-1.5B and LoRA

- **Qwen2.5-1.5B-Instruct** is small enough to train and run on one 8 GB laptop GPU, reads Uzbek
  and Russian, and follows a chat format. Without training it gets only 46% (it does not know our
  label rules), so fine-tuning is needed.
- **LoRA** trains small low-rank matrices next to the frozen base weights instead of all
  1.54 billion parameters. Ours has **18.5 million trainable parameters (1.2%)**, the result is a
  **70 MB adapter** instead of a 3 GB model, and training takes minutes.

### Data preparation (`prepare_data.py`)

The data comes from the team's synthetic dataset. The rules keep the test score honest:

1. **Test set = 1,008 rows checked by hand** (`data/for_labeling.csv`, labeled by Rustam). None of
   their texts appear in train or val. The hand labels agree with the dataset labels on 99.5% of rows.
2. **Duplicates removed** (ignoring case), and large classes **capped at 400 rows** so food and
   transport do not drown the rest.
3. **Validation split by template**: "Korzinka #12" and "Korzinka #7" count as the same template,
   and one template is never in both train and val. 15% per class → **336 val rows**.
4. **Rare classes upsampled** to 150 rows → **1,917 train rows**.
5. Every row becomes a **chat**: a system prompt that lists the 9 categories, the description as
   the user message, and the category as the answer:

```json
{"messages": [
  {"role": "system", "content": "You categorize bank/payment transaction descriptions from Uzbekistan (Uzbek, Russian or mixed). Answer with exactly one category: food, transport, bills, shopping, health, education, entertainment, transfer, other."},
  {"role": "user", "content": "Korzinka non sut"},
  {"role": "assistant", "content": "food"}
]}
```

### Training (`train.py`)

| Setting | Value |
|---|---|
| Base model | `Qwen/Qwen2.5-1.5B-Instruct` |
| LoRA | rank 16, alpha 32, dropout 0.05 |
| LoRA target layers | all attention (`q_proj k_proj v_proj o_proj`) and MLP (`gate_proj up_proj down_proj`) layers |
| Loss | only on the answer tokens: the prompt tokens are masked with -100, so the model learns to answer, not to repeat the prompt |
| Epochs / batch / max length | 3 / 16 / 160 tokens |
| Optimizer | AdamW, learning rate 2e-4, cosine schedule, 5% warmup |
| Precision | bf16 (fp16 with fp32 LoRA weights on GPUs without bf16, e.g. a Colab T4) |
| Memory | gradient checkpointing, so it fits in 8 GB |
| Model selection | val loss after every epoch, the best epoch is kept |
| Seed | 42 |

On our RTX 4060 Ti (8 GB) training took **7 minutes** (120 steps per epoch). The best val loss
(**0.030**) came after the first epoch, and that checkpoint was kept. The same training runs on a
free Colab or Kaggle T4 with `train_colab.ipynb`.

### Inference (`categorize.py`)

1. The adapter is **merged** into the base model once at load time (`merge_and_unload`), so there is
   no LoRA overhead per request.
2. float16 on a GPU (~3 GB), float32 on the CPU. It uses CUDA, Apple MPS or the CPU.
3. **Greedy decoding** of at most 5 new tokens, in batches with left padding.
4. The answer is mapped to one of the 9 labels. Anything else becomes `other`.
5. Errors are raised on purpose: the backend catches them and falls back to keyword rules, so a
   missing GPU or adapter never breaks the app.
6. The model was trained on expenses, so for income the backend keeps only `transfer` (money from
   a person) and uses `other` for the rest (salary, bonus).

The backend loads the model in a background thread at startup and logs `categorizer ready`.
It then takes about 0.1 s per transaction on the GPU.

### Evaluation

We compared the fine-tuned model with baselines and with two small networks we wrote from scratch,
all on the same sets and metrics (`experiments/`). Besides val and test, we made a **messy set**:
180 hard hand-written rows (20 per class) with merchants never seen in training (Havas, Wolt,
Texnomart, Uber), typos, slang, bank-style strings and Russian in Latin letters. It was drafted with
an AI assistant and checked by us.

| Model | Built by | Val acc % | Test acc % | Messy acc % | Messy macro-F1 | ms / text |
|---|---|---|---|---|---|---|
| Majority class | trivial baseline | 17.9 | 11.1 | 11.1 | 2.2 | 0.0 |
| TF-IDF words + LogReg | team, scikit-learn | 98.2 | 99.7 | 43.9 | 48.2 | 0.01 (CPU) |
| TF-IDF char 2-5 + LogReg | team, scikit-learn | 100.0 | 100.0 | 49.4 | 51.6 | 0.04 (CPU) |
| Char-BiLSTM | team, from scratch | 99.4 | 99.2 | 25.0 | 23.7 | 0.24 (CPU) |
| Char-CNN | team, from scratch | 100.0 | 100.0 | 36.7 | 37.8 | 0.11 (CPU) |
| Qwen2.5-1.5B zero-shot | reused, no training | 42.3 | 46.1 | 46.1 | | |
| **Qwen2.5-1.5B + LoRA r16 (ours)** | reused Qwen + our fine-tuning | 99.1 | 99.5 | **77.8** | **78.8** | 11.7 (GPU) |

**What it shows.** On our own templated data every trained model scores 99–100%, so that test
cannot tell them apart. On the messy set the small models fall to 25–49%, because they only know
the merchants from training. The fine-tuned LLM keeps **77.8%**: it brings its own knowledge of
brands and both languages, and fine-tuning teaches it our labels (from 46% zero-shot to 99.5% on
test). The cost is size and speed: 1.5 billion parameters and about 1000× slower than TF-IDF,
still fast enough for one transaction at a time.

**Limits.** The dataset is synthetic and templated, so the 99% scores are optimistic. The messy
set is small (180 rows) and is not real bank data. A few labels are judgement calls (gym = health,
rent = bills).

### Reproduce it

Needs an NVIDIA GPU (8 GB is enough) and Python 3.10–3.13. From the repo root:

```bash
python run.py setup                  # venv with CUDA PyTorch, transformers, PEFT
python run.py train                  # data -> prepare_data.py -> train.py -> evaluate.py
```

or step by step:

```bash
python data/generate.py
python data/make_labeling_sample.py
python models/categorizer/prepare_data.py
python models/categorizer/train.py            # CUDA out of memory? add --batch 8
python models/categorizer/evaluate.py
python models/categorizer/categorize.py "Korzinka non sut" "Yandex Go" "Payme Beeline"
```

The adapter is saved to `models/categorizer/adapter/`, where the backend finds it. Stop the backend
while training: training needs the whole GPU. To rerun the comparison table, see
[models/categorizer/experiments/README.md](models/categorizer/experiments/README.md).
