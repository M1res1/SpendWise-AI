# SpendWise — Frontend (Streamlit dashboard)

Owner: Anvarjon · Team 39 Kafka

Five screens: **Overview** (KPIs, spending by category pie chart, monthly spending vs income), **Add transaction**
(the category is picked automatically by AI if left on *Auto*), **History** (filters + CSV export),
**Forecast** (next day / 7 days / 30 days line chart and overspending warning), **Alerts**.

## Run with mock data (no backend needed)

```bash
cd frontend
pip install -r requirements.txt
streamlit run app.py
```

## Run with the backend

1. Start the backend (see `backend/README.md`), e.g. from the repo root: `docker compose up --build`,
   then load the demo dataset. Check http://localhost:8000/health
2. Start the dashboard pointed at it:

```bash
cd frontend
SPENDWISE_API_URL=http://localhost:8000 streamlit run app.py              # Linux / macOS / Git Bash
$env:SPENDWISE_API_URL="http://localhost:8000"; streamlit run app.py      # Windows PowerShell
```

The sidebar shows **Data source: API** and **Data up to: 2026-11-22**.

How the dashboard uses the backend:

- **Users:** the backend has no "list users" endpoint, so the sidebar has a **User ID** box (demo dataset: 1–50)
  and calls `GET /users/{id}`. If `GET /users` is added later, the sidebar switches to a dropdown automatically.
- **"Today"** is the user's newest transaction date, the same rule the backend uses for forecasts and alerts
  (the demo dataset ends on 2026-11-22). The *Add transaction* form also defaults to that date, so a demo entry
  does not leave empty days in the charts.
- **Category "Auto (AI)"** sends no `category`, so the backend's `categorize()` picks it.
- **Forecast** shows the model name returned by the backend (e.g. `baseline-mean30` until Islom's model is plugged in).

## Tests

```bash
pytest -q                                            # mock mode
SPENDWISE_API_URL=http://localhost:8000 pytest -q    # also checks every screen against the running backend
```

## Files

| File | What it does |
|---|---|
| `app.py` | The 5 screens (UI only, no data logic) |
| `api_client.py` | `ApiClient` (backend, converts its JSON to the shapes the screens use) and `MockClient` (mock data), same methods |
| `mock_data.py` | Uzbek-style mock transactions for 4 users, plus a keyword stand-in for `categorize()` |
| `test_app.py` | Smoke tests for every screen, in mock and API mode |

## Backend endpoints used

| Screen | Endpoints |
|---|---|
| Sidebar | `GET /users/{id}`, `GET /transactions?user_id&limit=1` (newest date) |
| Overview | `GET /transactions`, `GET /stats/by-category`, `GET /forecast?period=month`, `GET /alerts` |
| Add transaction | `POST /transactions` |
| History | `GET /transactions?user_id&from&to` (paged, `limit=1000`) |
| Forecast | `GET /forecast?period=day\|week\|month`, `GET /transactions` |
| Alerts | `GET /alerts` |
