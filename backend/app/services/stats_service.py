from datetime import date

from sqlalchemy.orm import Session

from app.repositories.transaction_repository import TransactionRepository
from app.schemas.stats import CategoryStat, CategoryStats
from app.services.transaction_service import check_range
from app.services.user_service import UserService


class StatsService:
    def __init__(self, db: Session):
        self.transactions = TransactionRepository(db)
        self.user_service = UserService(db)

    def by_category(self, user_id: int, date_from: date | None,
                    date_to: date | None) -> CategoryStats:
        self.user_service.get(user_id)
        check_range(date_from, date_to)
        rows = self.transactions.expenses_by_category(user_id, date_from, date_to)
        total = sum(t for _, t, _ in rows)
        cats = [CategoryStat(category=name, total=round(t, 2), count=c,
                             share=round(t / total, 4) if total else 0.0)
                for name, t, c in sorted(rows, key=lambda r: -r[1])]
        return CategoryStats(user_id=user_id, date_from=date_from, date_to=date_to,
                             total=round(total, 2), categories=cats)
