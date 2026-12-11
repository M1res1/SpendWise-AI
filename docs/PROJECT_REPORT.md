# SpendWise-AI — Project Report

**Course:** Artificial Intelligence [202602-SOC4040], Fall 2026  
**Institution:** Inha University in Tashkent  
**Team:** 39  
**Repository:** https://github.com/M1res1/SpendWise-AI  
**Date:** 11 December 2026

| Member | Student ID | Main responsibility |
|---|---|---|
| Ulug'bek Po'latov | U2310205 | Team lead; LLM fine-tuning (categorizer) |
| Begzod Olimjonov | U2310195 | Backend and database (FastAPI, PostgreSQL) |
| Islom Nigmatov | U2310183 | Spending forecast model (LSTM) |
| Mirsaidbek Oblokulov | U2310192 | Dataset generator, Docker, CI |
| Rustam Sanakulov | U2310234 | Data labeling, testing, report |
| Anvarjon Pardayev | U2310201 | Streamlit dashboard, slides |

**One-sentence summary.** SpendWise-AI lets a person in Uzbekistan record an expense by writing
one ordinary sentence in Uzbek, then categorizes it with a fine-tuned language model, forecasts
next month's spending with a neural network we trained, and warns the user before they overspend.

---

## 1. Problem definition and relevance

Most people in Uzbekistan do not track their spending. Money moves through several apps and
cards at once (Payme, Click, Uzcard, Humo), each one showing only its own share, so nobody sees
the whole picture. Existing budgeting apps do not fit this situation for three reasons:

1. **They expect English and foreign merchants.** A line like `Korzinka non sut` or
   `Пополнение Uzmobile` means nothing to them.
2. **They demand manual data entry into forms.** Choosing a category, a date and an amount from
   drop-down menus for every purchase is slow, so people stop after a few days.
3. **They only look backwards.** They show what was spent, not what is about to be spent.

**Our problem statement.** Build a system where recording a transaction costs one short sentence
in the user's own language, where the category is decided by the system rather than the user, and
where the user is warned *before* the month goes wrong rather than after.

**Why this needs AI.** Each of the three parts is a genuine AI problem:

- *Understanding the sentence.* "kecha taksiga 40 ming va tushlikka 60 ming" has to become two
  transactions with amounts, a date and types. Uzbek number words, suffixes and date expressions
  make this a language problem, not a parsing-by-hand problem.
- *Choosing the category.* Short, noisy, bilingual merchant strings have to be mapped to nine
  classes. This is text classification where the hard part is generalizing to merchants never
  seen in training.
- *Predicting spending.* Daily spending is a noisy time series with weekly and monthly structure.
  Forecasting it is a sequence-modelling problem.

**Scope.** We deliberately kept the scope to one country, one currency (UZS), nine categories and
two interfaces, so that we could finish all three AI components and a working application rather
than half-build something larger.

---

## 2. Proposed solution

SpendWise-AI is a complete application, not a notebook. A user writes a sentence in a Telegram
bot or a web dashboard, and the system does the rest.

```
User: kecha taksiga 40 ming va tushlikka 60 ming

SpendWise:
  1) rule parser     -> 2 transactions, 40 000 UZS and 60 000 UZS, both dated yesterday
  2) categorizer LLM -> transport, food
  3) saved to PostgreSQL
  4) dashboard       -> updated charts, forecast and alerts
```

What the finished system offers:

| Feature | How it works |
|---|---|
| One-sentence entry | Our own Uzbek rule parser finds amount, type and date; it splits a message that holds several transactions |
| Automatic categorization | Fine-tuned Qwen2.5-1.5B + LoRA assigns one of nine categories |
| Spending overview | Totals, category breakdown, monthly spending against income, searchable history with CSV export |
| Forecast | Our LSTM predicts the next day, week and month |
| Overspending alerts | Three rules comparing the forecast and the current pace against the user's income |

**What makes it useful.** The cost of recording a purchase drops to a few seconds of typing in the
language people actually use. The system then turns that into something the user cannot easily do
themselves: an honest forecast of where the month is heading.

---

## 3. Methodology and implementation

### 3.1 Architecture

```
 Telegram bot (aiogram)              Streamlit dashboard
            \                               /
             \--------- HTTP (JSON) -------/
                            |
                            v
            Backend API (FastAPI)
              routes -> services -> repositories -> models
                            |
        +-------------------+-------------------+
        |                   |                   |
   entry_parser.py     categorizer          forecaster
   (our rules)       (Qwen + LoRA)         (our LSTM)
                            |
                            v
                PostgreSQL (users, categories,
                transactions, predictions)
```

The backend is a layered monolith: routes validate input, services hold the rules, repositories
hold all the SQL, and a thin adapter layer loads the two models. Every model has a fallback, so
the application never breaks if a model cannot be loaded: the categorizer falls back to keyword
rules, the forecaster to a 30-day average. `GET /health` reports which version is live. This
design also meant the three model owners could work independently against a fixed function
signature.

Everything runs in Docker: database, backend, dashboard, bot and an optional tunnel for opening
the dashboard inside Telegram. A single `start.bat` / `start.sh` brings the whole system up and
gives the backend the GPU when one is present.

### 3.2 Component 1 — Uzbek sentence parser (built from scratch, rule-based)

`backend/app/services/entry_parser.py`, written by the team with no external library.

- **Amounts** as digits (`40 000`, `40,000`, `1,5 mln`) or as Uzbek number words with suffixes
  (`qirq ming`, `ikki yuz ellik mingga`, `bir yarim million`). The parser composes number words
  the way Uzbek does — units, tens, and the scales *yuz*, *ming*, *million*, *milliard* — and
  strips the 13 suffixes that can follow a numeral.
- **Rejects false amounts:** counts (`uchta non` = three breads) and years (`2026 yilda`) are not
  money. Amounts in foreign currency get a clear message instead of a wrong record.
- **Dates:** `bugun`, `kecha`, `o'tgan kuni`, `12 mayda`, `12.05`, `12.05.2026`. A date with no
  year that would fall in the future is read as last year.
- **Income or expense** from verbs and nouns, with conflict rules: `oylik to'lov` ("monthly
  payment") is an expense even though *oylik* usually means salary.
- **Several transactions in one message**, split on `va`, `hamda`, `keyin`, commas and newlines. A
  part with no date or verb borrows it from its neighbours, because Uzbek places the shared verb
  at the end: `akamdan 500 ming va opamdan 300 ming keldi` gives two incomes. A part without a
  price joins the next one (`non va sut 20 ming` is one purchase), unless it is a counted purchase
  with its own verb (`1 kg un oldim, va 5,000 ga suv`): then it is reported as missing a price
  instead of being merged into the water.

We chose rules rather than a model here because the grammar of Uzbek numerals is regular and
finite, the result is instant and needs no GPU, and every decision can be explained to the user.
The parser is covered by **52 test cases**.

### 3.3 Component 2 — Transaction categorizer (reused base model, fine-tuned by us)

Described in full in Section 5, because its development was driven by the experiments.

### 3.4 Component 3 — Spending forecast (built and trained from scratch)

`models/forecast/`, a 1-layer LSTM with hidden size 32, written and trained in PyTorch by the team.

- **Input:** the last 60 days of daily spending, each divided by the window's own mean, so one
  model serves users who spend 1 million and users who spend 10 million a month. Calendar
  features (weekday and day-of-month as sine/cosine pairs) are added to every step.
- **Output:** all 30 following days at once, as a per-day multiplicative correction of the 30-day
  mean. The final layer is initialised to zero, so the untrained model is exactly the baseline and
  training can only improve on it.
- **Guard rails:** single-day spikes are clipped at 15× the mean, and the correction is bounded,
  so one laptop purchase cannot distort a month.
- **Deployment trick:** after training, the weights are exported to `lstm_weights.json` and the
  forward pass is re-implemented in **pure Python**. The backend therefore runs the LSTM with no
  NumPy and no PyTorch. The training script asserts that the pure-Python output matches PyTorch.

### 3.5 Component 4 — Overspending alerts (rules)

| Alert | Condition |
|---|---|
| Overspending | the 30-day forecast exceeds the monthly income (danger) or 90% of it (warning) |
| Income pace | this month's spending already exceeds the income, or will at the current daily rate |

"Income" here is the stated monthly income plus any other income recorded this month (a bonus,
cashback, a gift). Recorded salary (`maosh`, `oylik`, `avans`, `зарплата`) is not added again,
because the stated income already contains it.
| Category spike | a category's last 30 days exceed twice its usual 30-day level and 200 000 UZS |

Run over the 50 demo users with the LSTM active: 13 receive an overspending warning, 21 an
income-pace warning, 33 at least one category spike, and 12 receive no warning at all.

### 3.6 What we built versus what we reused

| Part | Status |
|---|---|
| Dataset generator, hand-labeled test set, messy test set | **built by the team** |
| Data cleaning and preparation pipeline | **built by the team** |
| Uzbek sentence parser | **built by the team** |
| Forecast LSTM: design, training, evaluation, pure-Python export | **built by the team** |
| Char-CNN and char-BiLSTM (comparison models) | **built by the team, from scratch** |
| Backend, database schema, API, alert rules | **built by the team** |
| Telegram bot, Streamlit dashboard, Docker setup, CI | **built by the team** |
| Categorizer fine-tuning: data, configuration, training, evaluation | **built by the team** |
| Qwen2.5-1.5B-Instruct base model | **reused** (Alibaba Qwen, Apache-2.0) |
| PyTorch, transformers, PEFT, scikit-learn, FastAPI, SQLAlchemy, Streamlit, aiogram, Plotly | **reused** (open-source libraries) |
| ngrok | **reused** (tunnel service, only to open the dashboard inside Telegram) |
| Gapi speech-to-text API (gapi.uz) | **reused** (external service, turns voice messages into text) |
| Kaggle "My Expenses Data" | **reused for reference only**, to check realistic columns and categories; not used for training |
| AI coding assistants | **used** for code and documentation help, reviewed by the team |

---

## 4. Dataset

### 4.1 How the data was obtained

No public dataset of Uzbek transaction descriptions exists. We therefore **created our own**
with a generator written by the team (`data/generate.py`, standard library only, seed 42):

- **50 users**, each with a monthly income and 6–12 months of history.
- **27,713 transactions** in total.
- Descriptions in Uzbek (Latin) and Russian (Cyrillic), often mixed, built from real merchants
  and services used in Uzbekistan: Korzinka, Havas, Makro, Yandex Go, Payme, Click, Uzmobile,
  Beeline, Uzum Market, Dori-Darmon, kommunal payments and so on.
- Realistic behaviour: fixed monthly bills, a monthly salary, occasional incoming transfers,
  more purchases at weekends, and lognormal amounts so that a few large purchases occur.
- Nine categories: food, transport, bills, shopping, health, education, entertainment, transfer,
  other. Amounts in UZS, dates in ISO format.

**Honest assessment.** Synthetic data is the main weakness of the project, and we treat it as
such throughout this report. We reduced the risk in two ways: a hand-labeled test set, and a
separate hand-written "messy" set designed to break a model that has only memorised our templates.

### 4.2 Labeling

A sample of **1,008 transactions** was exported (`data/for_labeling.csv`, descriptions only, with
the generator's labels hidden) and labeled by hand by a team member. The hand labels agree with
the generator's labels on **99.5%** of rows, which tells us the generator's label rules are
consistent. This hand-labeled set became the categorizer's test set.

A second set, **180 rows (20 per class)**, was written specially to be hard
(`models/categorizer/data/messy_test.csv`). It contains merchants that appear nowhere in training
(Havas, Wolt, Texnomart, Uber), typos, slang, bank-style strings and Russian written in Latin
letters. It was drafted with the help of an AI assistant and then checked and corrected by the
team.

### 4.3 Cleaning and preparation

`models/categorizer/prepare_data.py`. Each rule exists to stop the test score from being
flattering:

| Step | Before | After |
|---|---|---|
| Start from all generated transactions | 27,713 rows | — |
| Remove every text that appears in the hand-labeled test set | — | no test text can leak into training |
| Remove case-insensitive duplicates | `Korzinka non sut` appears many times | one row each |
| Cap each class at 400 rows | food and transport dominate | nine balanced classes |
| Split validation **by template** (`Korzinka #12` and `Korzinka #7` are one template) | a random split would put the same template on both sides | 336 validation rows, no shared template |
| Upsample rare classes in training to 150 rows | education and health were thin | 1,917 training rows |

Final sets: **1,917 train / 336 validation / 1,008 test (hand-labeled) / 180 messy**.

Each row is then formatted as a chat example, because the base model is instruction-tuned:

```json
{"messages": [
  {"role": "system", "content": "You categorize bank/payment transaction descriptions from Uzbekistan (Uzbek, Russian or mixed). Answer with exactly one category: food, transport, bills, shopping, health, education, entertainment, transfer, other."},
  {"role": "user", "content": "Korzinka non sut"},
  {"role": "assistant", "content": "food"}
]}
```

The forecast model uses a different preparation: transactions are aggregated into one total per
user per day, missing days are filled with zero, and each user's last 60 days are held out for
testing, with the 45 days before that used only to choose the best epoch.

---

## 5. Experiments, results and model selection

### 5.1 Categorizer: seven approaches compared

Every model was scored on the **same sets** with the **same metrics**. "Messy" is the hard
hand-written set described in Section 4.2.

| # | Model | Built by | Val acc % | Test acc % | Messy acc % | Messy macro-F1 | ms / text |
|---|---|---|---|---|---|---|---|
| 1 | Majority class | trivial baseline | 17.9 | 11.1 | 11.1 | 2.2 | 0.0 (CPU) |
| 2 | TF-IDF words + LogReg | team, scikit-learn | 98.2 | 99.7 | 43.9 | 48.2 | 0.01 (CPU) |
| 3 | TF-IDF char 2–5 + LogReg | team, scikit-learn | 100.0 | 100.0 | 49.4 | 51.6 | 0.04 (CPU) |
| 4 | Char-BiLSTM | team, from scratch | 99.4 | 99.2 | 25.0 | 23.7 | 0.24 (CPU) |
| 5 | Char-CNN | team, from scratch | 100.0 | 100.0 | 36.7 | 37.8 | 0.11 (CPU) |
| 6 | Qwen2.5-1.5B zero-shot | reused, no training | 42.3 | 46.1 | 46.1 | — | — |
| 7 | **Qwen2.5-1.5B + LoRA r16 (chosen)** | reused base + our fine-tuning | 99.1 | **99.5** | **77.8** | **78.8** | 11.7 (GPU) |

**Reading the table.** On our own templated test set, five different models all score 99–100%.
That test cannot separate them, and if we had stopped there we would have shipped a TF-IDF model
and believed it was perfect. The messy set is what actually decides the question: the classic and
from-scratch models collapse to 25–49%, because they only know the merchants they were trained on,
while the fine-tuned LLM keeps **77.8%**.

**Why the fine-tuned LLM won.** It arrives already knowing that Havas is a supermarket, that Wolt
delivers food and that *аптека* means pharmacy — knowledge that cannot be learned from 1,917
examples. Fine-tuning does not teach it the world; it teaches it our nine labels and our answer
format, which lifts it from 46.1% zero-shot to 99.5% on test.

**The trade-off we accepted.** The chosen model is 1.54 billion parameters and about 1000× slower
than TF-IDF (11.7 ms against 0.01 ms per text on a GPU, roughly 1 s on a CPU). We accepted this
because transactions arrive one at a time from a human typing a sentence, so 11.7 ms is invisible,
and because a wrong category is a visible, annoying error for the user. We kept the keyword rules
as a fallback so that machines without a GPU or without the adapter still run the application.

### 5.2 How the chosen model was fine-tuned

**Why LoRA.** Full fine-tuning of 1.54 billion parameters does not fit on an 8 GB laptop GPU.
LoRA freezes the base weights and trains small low-rank matrices beside them: **18.5 million
trainable parameters, 1.2% of the model**, producing a **70 MB** adapter instead of a 3 GB model.

| Setting | Value |
|---|---|
| Base model | `Qwen/Qwen2.5-1.5B-Instruct` |
| LoRA | rank 16, alpha 32, dropout 0.05 |
| Target layers | all attention (`q,k,v,o_proj`) and MLP (`gate,up,down_proj`) layers |
| Loss | computed on the answer tokens only; prompt tokens masked with -100 |
| Epochs / batch / max length | 3 / 16 / 160 tokens |
| Optimizer | AdamW, lr 2e-4, cosine schedule, 5% warm-up |
| Precision | bf16 (fp16 with fp32 LoRA weights on GPUs without bf16, e.g. a Colab T4) |
| Memory | gradient checkpointing |
| Model selection | lowest validation loss, evaluated every epoch |
| Seed | 42 |

Training took **7.3 minutes** on an RTX 4060 Ti (8 GB), 120 steps per epoch. The best validation
loss, **0.030**, was reached after the **first** epoch, and that checkpoint was kept; the two
further epochs did not improve it. Masking the prompt tokens mattered: without it the model
learns to repeat the input instead of answering with a label.

At inference the adapter is merged into the base weights once at start-up, so there is no
per-request overhead. The model runs in float16 on a GPU (~3 GB) or float32 on a CPU, decodes
greedily for at most 5 tokens, and the answer is mapped onto the nine labels; anything
unrecognised becomes `other`. Because the model was trained on expenses, the backend keeps only
`transfer` for income and files the rest as `other`.

### 5.3 Forecast model: three approaches compared

Time-based split: the last 60 days of every user held out, 3,297 training windows and 1,550 test
forecasts, 50 users, seed 42.

| Model | Period | MAE (UZS) | RMSE | WAPE | MAE vs baseline |
|---|---|---:|---:|---:|---:|
| baseline-mean30 | day | 139,165 | 213,783 | 82.8% | — |
| baseline-mean30 | week | 430,252 | 594,085 | 36.2% | — |
| baseline-mean30 | month | 1,254,427 | 1,779,422 | 23.2% | — |
| seasonal-weekday4 | day | 152,705 | 239,765 | 90.8% | −9.7% |
| seasonal-weekday4 | week | 435,532 | 601,685 | 36.6% | −1.2% |
| seasonal-weekday4 | month | 1,418,029 | 1,942,114 | 26.3% | −13.0% |
| **lstm-h32 (chosen)** | day | 135,671 | 212,132 | 80.7% | **+2.5%** |
| **lstm-h32 (chosen)** | week | 408,954 | 583,658 | 34.4% | **+5.0%** |
| **lstm-h32 (chosen)** | month | 1,191,143 | 1,632,470 | 22.1% | **+5.0%** |

**What we learned.** The seasonal weekday average looked like the obvious improvement over a flat
mean, and it was **worse than the baseline on every horizon**. Weekday effects in individual
spending are weaker than the day-to-day noise, so the extra parameters only added variance. The
LSTM beats the baseline by 5% on the week and month horizons, which are the ones the application
shows. We report this honestly: a 5% gain is real but modest, and daily spending is close to
irreducibly noisy (WAPE above 80% for a single day, against 22% for a month).

### 5.4 Testing

| Area | Tests |
|---|---|
| Backend (parser, API, services, model adapters, bootstrap) | 91 |
| Telegram bot (reply formatting, signed links) | 10 |
| Dashboard (all five screens, mock and live-API mode) | 8 |
| **Total** | **109** |

Tests run against SQLite with the models replaced by their fallbacks, so they need neither a
database server nor a GPU. GitHub Actions runs linting, the backend and bot tests, and a Docker
Compose validation on every pull request.

---

## 6. Deployment and live demo

The application is deployed locally with Docker and is the thing we demonstrate.

| Service | What it is |
|---|---|
| `db` | PostgreSQL 16 |
| `backend` | FastAPI, loads the fine-tuned adapter and the LSTM weights at start-up |
| `frontend` | Streamlit dashboard, five screens |
| `bot` | Telegram bot (aiogram) |
| `ngrok` | optional tunnel, so the dashboard can open inside Telegram as a Mini App |

**Meeting the course requirements.** The system runs entirely on a team laptop; nothing is
required to be online. There are two user interfaces. Input is free text and the answer comes
back live. **Both models are loaded from saved files** — the LoRA adapter and `lstm_weights.json` —
and nothing is trained during the demo. The README gives the installation and start-up steps, and
on a machine with Docker the whole system starts with one double-click of `start.bat`.

**Demo script.** Open the dashboard, pick a demo user, write *"kecha taksiga 40 ming va tushlikka
60 ming"* in Quick entry, and show the two drafts that come back categorized as transport and
food. Save them, then move to the Forecast and Alerts screens. Finally, send the same sentence to
the Telegram bot to show that the bot, the dashboard and the API share one backend and one model.
`GET /health` can be shown to prove the real models are live (`categorizer: llm`,
`forecaster: lstm`) rather than the fallbacks.

**Robustness.** Unexpected input is handled rather than crashing: a sentence with no amount gets a
helpful reply in Uzbek, a foreign-currency amount is refused with an explanation, voice messages
are turned into text by an external speech-to-text API and then go through the same parser (photos
get a short "text or voice only" answer), and if the backend is unreachable both interfaces say
so instead of failing.

---

## 7. Challenges and how we solved them

**1. Our own test set was too easy, and nearly fooled us.**
Five different models scored 99–100% on the hand-labeled test set. Had we trusted it, we would
have concluded that a TF-IDF model was as good as anything else and that the project was finished.
We solved this by writing the 180-row messy set by hand, with merchants deliberately absent from
training. It immediately separated the models — 25–49% for the small ones against 77.8% for the
fine-tuned LLM — and it is the single most useful thing we built for evaluating our work. The
lesson is that a test set drawn from the same generator as the training data measures memorisation,
not generalisation.

**2. Fitting a 1.5-billion-parameter model onto an 8 GB laptop GPU.**
Full fine-tuning was impossible, and our first attempts ran out of memory. Three changes made it
fit: LoRA instead of full fine-tuning (1.2% of parameters trained), gradient checkpointing, and
bf16 precision. Training then took 7 minutes. We also had to handle GPUs without bf16 support,
such as the free Colab T4, by keeping the LoRA weights in fp32 while the base runs in fp16.

**3. Getting a neural forecast into the backend without shipping PyTorch to it.**
Adding PyTorch to the API container for a model with a few thousand parameters was disproportionate.
We trained in PyTorch, exported the weights to JSON, and re-implemented the LSTM forward pass in
pure Python, with an automatic check in the training script that both produce identical numbers.

**4. Uzbek number words in free text.**
"o'n besh ming" is 15,000, but "uchta" is a count and "2026" is a year. The apostrophe in words
like *o'n* is typed seven different ways besides the plain ASCII one (`ʻ` `ʼ` `’` `‘` `` ` `` `´` `′`), and is often dropped
altogether, so the parser normalises all of them first. The rest is a suffix-stripping
tokenizer over a small vocabulary of numerals — 13 suffixes can follow a numeral — plus explicit
rejection rules, driven by test cases we kept adding whenever a team member found a sentence that
broke it. There are 52 of them now.

**5. One Python environment could not hold the whole project.**
The backend pins FastAPI 0.115, while the current Streamlit requires a newer Starlette, and
installing both breaks the backend's imports. Rather than downgrade the dashboard or unpin the
backend, we gave each its own virtual environment and its own container.

---

## 8. Limitations and future work

We state these plainly because they affect how our numbers should be read.

- **The dataset is synthetic and template-based.** The 99.5% test accuracy is optimistic and does
  not predict performance on real bank statements. The 77.8% on the messy set is a better estimate,
  and even that comes from 180 rows written by us.
- **The messy set is small** and some of its labels are judgement calls (is a gym *health* or
  *entertainment*? is rent *bills*?). Different annotators would disagree on a few rows.
- **The forecast gain is modest.** 5% better than a 30-day average on the week and month horizons.
  Daily forecasts are barely better than the mean, and we do not present them as reliable.
- **The categorizer was trained on expenses only**, so income is handled by a rule rather than by
  the model.
- **The parser covers Uzbek**, not Russian sentence structure, and not free-form English.
- **No real users.** The system has never been used with real money or real people.

**Future work.** Collect real anonymised transaction descriptions, with consent, and re-measure
everything on them. Learn from user corrections, since the database already records whether a
category came from the user or the model. Quantize the adapter so the categorizer runs quickly on
a CPU-only machine. Add budgets per category, and extend the forecast to predict per-category
spending rather than one total.

---

## 9. Reuse disclosure

In line with the course rule that reuse must be stated:

| Reused item | Source and licence | What we used it for |
|---|---|---|
| Qwen2.5-1.5B-Instruct | Alibaba Qwen, Apache-2.0 | base model; we fine-tuned it with LoRA. Not trained by us |
| PyTorch, transformers, PEFT, datasets, scikit-learn | open-source libraries | training, fine-tuning and evaluation |
| FastAPI, SQLAlchemy, Alembic, PostgreSQL, Streamlit, Plotly, aiogram, pandas | open-source libraries | backend, dashboard and bot |
| ngrok (`ngrok/ngrok` image) | commercial service, free plan | only to give the dashboard a public https address so Telegram can open it |
| Gapi speech-to-text API (gapi.uz) | commercial service, 60 free minutes a day | turns the bot's voice messages into Uzbek text, which then goes through our own parser. Not trained or hosted by us |
| Kaggle "My Expenses Data" (Tharun Prabu) | Kaggle | reference only, to sanity-check column structure and category names. **Not used for training** |
| AI coding assistants | — | help with writing code and documentation, and drafting the messy test set; all output was reviewed and corrected by the team |

Everything else — the dataset generator, the labeling, the preparation pipeline, the Uzbek parser,
the LoRA fine-tuning setup and its evaluation, the forecast LSTM, the two from-scratch comparison
networks, the backend, the database design, the alert rules, the bot, the dashboard, the Docker
setup and the CI — was built by the team.

---

## 10. Individual contributions

| Member | Contribution |
|---|---|
| **Ulug'bek Po'latov** | Team lead. Categorizer: data preparation pipeline, LoRA fine-tuning, evaluation scripts, the seven-model comparison study, the messy test set, integration of the model into the backend |
| **Begzod Olimjonov** | Backend and database: FastAPI layered architecture, PostgreSQL schema and Alembic migrations, REST API, statistics, alert rules, the ML adapter layer with fallbacks, backend tests |
| **Islom Nigmatov** | Forecast model: LSTM design and training in PyTorch, feature engineering, baselines and comparison, the pure-Python export used in production |
| **Mirsaidbek Oblokulov** | Dataset generator, Docker and Docker Compose setup, GPU configuration, GitHub Actions CI, repository maintenance |
| **Rustam Sanakulov** | Hand-labeling of the 1,008-row test set, testing, data source documentation, report |
| **Anvarjon Pardayev** | Streamlit dashboard: all five screens, charts, API client with a mock mode, dashboard tests, presentation slides |

*[Each member should check and expand their own row before submission.]*

---

## 11. How to run it

Full instructions are in the repository README. In short:

```
1. Install Docker Desktop.
2. Copy .env.example to .env and set POSTGRES_PASSWORD (and BOT_TOKEN for the bot).
3. Place the LoRA adapter in models/categorizer/adapter/.
4. Double-click start.bat (Windows) or run ./start.sh (macOS / Linux).
```

The dashboard opens at `http://localhost:8501`, the API documentation at
`http://localhost:8000/docs`. The first start downloads PyTorch and the Qwen base model and loads
50 demo users; later starts take seconds.

---

## 12. Conclusion

SpendWise-AI takes a sentence written the way an Uzbek speaker would actually say it and turns it
into tracked, categorized, forecast spending. All three AI components work and are integrated into
an application that a person can use: a rule parser we wrote, a language model we fine-tuned, and
a neural forecaster we designed, trained and then re-implemented in pure Python for deployment.

The result we are most confident in is not the headline accuracy but the comparison that produced
it. By building a test set designed to break our own models, we found that five approaches which
all looked perfect differed by 50 percentage points in the only measurement that matters —
performance on text they had never seen. That is why the final system uses a fine-tuned language
model, and why we can say what it costs and where it fails.

**Takeaway:** the hard part of applying AI to a local problem is not training the model; it is
building an honest way to tell whether it actually works.
