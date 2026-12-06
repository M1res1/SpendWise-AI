"""ORM models (one table per file). Importing this package registers all tables."""
from app.models.category import Category
from app.models.prediction import Prediction
from app.models.transaction import Transaction
from app.models.user import User

__all__ = ["Category", "Prediction", "Transaction", "User"]
