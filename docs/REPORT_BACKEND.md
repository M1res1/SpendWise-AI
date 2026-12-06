# Backend and database (report section draft)

## Role in the system

The backend is the single entry point of SpendWise: the user interface never talks
to the database or the models directly. It stores users and their transactions in
PostgreSQL, gives every new transaction a category with the fine-tuned language
model, and serves spending statistics, forecasts and overspending warnings through
a REST API built with FastAPI. The API is documented automatically with
OpenAPI/Swagger at `/docs`.

## Architecture

The backend is a layered (modular) monolith: one service that runs in one Docker
container, with the code split by responsibility.

1. **API layer** (`app/api/routes`): one module per resource (users, transactions,
   stats, forecast, alerts). It only validates input and returns responses.
2. **Schema layer** (`app/schemas`): Pydantic models that validate every request
   (for example, amount must be positive and category must be one of the nine) and
   define the shape of every response.
3. **Service layer** (`app/services`): the business rules, such as choosing a
   category, building a forecast and deciding when to warn the user.
4. **Repository layer** (`app/repositories`): all SQL queries, written with
   SQLAlchemy 2.0.
5. **ML adapter layer** (`app/ml`): loads the team's `categorize()` and
   `forecast()` functions.

A monolith was chosen over microservices because the project has one small team, one
database and a two-week schedule. The layers keep the code easy to change: a new
model or a new UI needs no change in the other layers.

## Database design

Four tables, created by an Alembic migration:

- `users` stores the monthly income, which the overspending check compares against.
- `categories` holds the nine fixed categories agreed by the team.
- `transactions` references a user and a category. `category_source` records
  whether the category came from the user, the model or the dataset, which lets us
  measure the model on real use. An index on `(user_id, date)` serves the
  date-range queries used by every screen.
- `predictions` stores every forecast that was returned, with the model name, so
  predictions can later be compared with what was actually spent.

Database constraints repeat the most important rules: amounts must be positive,
type must be `expense` or `income`, and income cannot be negative.

## Model integration

The models are loaded once, when they are first used. Each one has a fallback: if
the categorizer is missing or fails, keyword rules for Uzbek and Russian merchant
names are used; if the forecaster fails, the forecast is the average daily spending
of the last 30 days times the period length. The demo therefore always works, and
`/health` reports which version is running. The forecaster receives the user's last
120 days of daily spending from the database, so the forecasting code does not need
its own copy of the data.

## Overspending alerts

`GET /alerts` returns three kinds of warning:

1. **Overspending:** the forecast for the next 30 days is above the monthly income
   (danger) or above 90% of it (warning).
2. **Income pace:** spending in the current month is already above the income, or
   will pass it at the current daily rate.
3. **Category spike:** a category's spending in the last 30 days is more than twice
   its usual 30-day amount, measured over up to the previous 90 days.

On the 50 synthetic users, 22 receive an overspending warning, 21 an income-pace
warning and 12 receive no warning.

## Testing

27 automated tests (pytest with FastAPI's TestClient) cover every endpoint,
input validation, error codes (404 and 422), date filters, statistics, the baseline
forecast, the three alert rules, the keyword categorizer and the model fallback. They
run on SQLite in GitHub Actions on every pull request, and were also run against
PostgreSQL 16. The migration was checked in both directions (upgrade and downgrade),
and `alembic check` confirms it matches the models.
