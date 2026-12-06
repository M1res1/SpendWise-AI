# SpendWise — Frontend (Streamlit dashboard)

Owner: Anvarjon · Team 39 Kafka

Five screens: **Overview** (KPIs, spending by category pie chart, monthly spending vs income), **Add transaction**
(the category is picked automatically by AI if left on *Auto*), **History** (filters + CSV export),
**Forecast** (next day / 7 days / 30 days line chart and overspending warning), **Alerts**.

## Run

```bash
cd frontend
pip install -r requirements.txt
streamlit run app.py                 # mock data, no backend needed
```

Connect to the backend (Bekzod's FastAPI). Nothing else changes:

```bash
SPENDWISE_API_URL=http://localhost:8000 streamlit run app.py          # Linux / macOS
set SPENDWISE_API_URL=http://localhost:8000 && streamlit run app.py   # Windows cmd
```

The sidebar shows the active data source (**Mock data** or **API**).

Tests (mock mode): `pytest -q`

## Files

| File | What it does |
|---|---|
| `app.py` | The 5 screens (UI only, no data logic) |
| `api_client.py` | `ApiClient` (real backend) and `MockClient` (mock data), both with the same methods |
| `mock_data.py` | Uzbek-style mock transactions (Payme, Click, Uzum, Korzinka, Yandex Go, kommunal …) for 4 users, plus a keyword stand-in for `categorize()` |
| `test_app.py` | Smoke tests for every screen |

## API contract expected from the backend (for Bekzod)

All amounts are in UZS, all dates are `YYYY-MM-DD`. Categories: `food, transport, bills, shopping, health,
education, entertainment, transfer, other`. `type` is `expense` or `income`.

| Method & path | Query / body | Response |
|---|---|---|
| `GET /users` ¹ | – | `[{"id": 1, "name": "Aziza", "monthly_income": 3500000}]` |
| `POST /users` | `{"name": "...", "monthly_income": 3500000}` | the created user |
| `GET /transactions` | `user_id`, `from`, `to` | `[{"id", "user_id", "date", "amount", "type", "description", "category"}]` |
| `POST /transactions` | `{"user_id", "amount", "type", "description", "date", "category"?}` — if `category` is missing, the backend calls `categorize(description)` | the created transaction **including `category`** |
| `GET /stats/by-category` | `user_id`, `from`, `to` | `[{"category": "food", "total": 850000}]` (expenses only) |
| `GET /forecast` | `user_id`, `period` = `day` \| `week` \| `month` | see below |
| `GET /alerts` | `user_id` | `[{"level": "danger"\|"warning"\|"info"\|"success", "title": "...", "message": "..."}]` |

¹ `GET /users` is not in the original plan, but the dashboard needs it for the user selector.

`GET /forecast` response:

```json
{
  "user_id": 1,
  "period": "week",
  "model": "LSTM",
  "predictions": [{"date": "2026-12-03", "amount": 120000}, {"date": "2026-12-04", "amount": 95000}],
  "total": 215000,
  "predicted_month_total": 3900000,
  "monthly_income": 3500000
}
```

`predictions` has 1, 7 or 30 items (one per day). `predicted_month_total` is used for the overspending warning
(warning if it is greater than `monthly_income`).

FastAPI note: `from` is a Python keyword, so declare it as
`date_from: date | None = Query(None, alias="from")`.
