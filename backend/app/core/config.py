"""Settings read from environment variables (see docker-compose.yml)."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
# In Docker the models live in /app/models; locally they are in <repo>/models.
_default_models = BACKEND_DIR / "models"
if not _default_models.exists():
    _default_models = BACKEND_DIR.parent / "models"
MODELS_DIR = Path(os.getenv("MODELS_DIR", str(_default_models)))


def normalize_db_url(url: str) -> str:
    # docker-compose gives "postgresql://..."; we use the psycopg (v3) driver.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = normalize_db_url(
    os.getenv("DATABASE_URL", "postgresql://spendwise:spendwise@localhost:5432/spendwise")
)

# Python modules (inside MODELS_DIR) with the team's ML functions. Both are optional:
# if one cannot be imported, the backend uses a simple built-in fallback.
CATEGORIZER_MODULE = os.getenv("CATEGORIZER_MODULE", "categorizer.categorize")
FORECAST_MODULE = os.getenv("FORECAST_MODULE", "forecast.forecast")

CATEGORY_NAMES = ["food", "transport", "bills", "shopping", "health",
                  "education", "entertainment", "transfer", "other"]
