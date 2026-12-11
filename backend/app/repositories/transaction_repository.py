from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Category, Transaction


class TransactionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, tx_id: int) -> Transaction | None:
        return self.db.get(Transaction, tx_id)

    def add(self, tx: Transaction) -> Transaction:
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)
        return tx

    def delete(self, tx: Transaction) -> None:
        self.db.delete(tx)
        self.db.commit()

    def list_for_user(self, user_id: int, date_from: date | None, date_to: date | None,
             tx_type: str | None, limit: int, offset: int) -> tuple[int, list[Transaction]]:
        q = select(Transaction).where(Transaction.user_id == user_id)
        if date_from:
            q = q.where(Transaction.date >= date_from)
        if date_to:
            q = q.where(Transaction.date <= date_to)
        if tx_type:
            q = q.where(Transaction.type == tx_type)
        total = self.db.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = self.db.scalars(q.order_by(Transaction.date.desc(), Transaction.id.desc())
                               .limit(limit).offset(offset)).all()
        return total, list(rows)

    def income_rows(self, user_id: int, start: date, end: date) -> list[tuple[str, float]]:
        q = (select(Transaction.description, Transaction.amount)
             .where(Transaction.user_id == user_id, Transaction.type == "income",
                    Transaction.date >= start, Transaction.date <= end))
        return [(d or "", float(a)) for d, a in self.db.execute(q).all()]

    def first_date(self, user_id: int) -> date | None:
        return self.db.scalar(
            select(func.min(Transaction.date)).where(Transaction.user_id == user_id))

    def last_date(self, user_id: int) -> date | None:
        return self.db.scalar(
            select(func.max(Transaction.date)).where(Transaction.user_id == user_id))

    def daily_expenses(self, user_id: int, start: date, end: date) -> list[tuple[date, float]]:
        """Total expense per day from start to end (inclusive), zero-filled."""
        rows = self.db.execute(
            select(Transaction.date, func.sum(Transaction.amount))
            .where(Transaction.user_id == user_id, Transaction.type == "expense",
                   Transaction.date >= start, Transaction.date <= end)
            .group_by(Transaction.date)
        ).all()
        by_day = {d: float(total) for d, total in rows}
        days = (end - start).days + 1
        return [(start + timedelta(days=i), by_day.get(start + timedelta(days=i), 0.0))
                for i in range(days)]

    def expenses_by_category(self, user_id: int, start: date | None,
                             end: date | None) -> list[tuple[str, float, int]]:
        """(category, total, count) of expenses; uncategorized counts as "other"."""
        name = func.coalesce(Category.name, "other")
        q = (select(name, func.sum(Transaction.amount), func.count(Transaction.id))
             .select_from(Transaction)
             .outerjoin(Category, Transaction.category_id == Category.id)
             .where(Transaction.user_id == user_id, Transaction.type == "expense"))
        if start:
            q = q.where(Transaction.date >= start)
        if end:
            q = q.where(Transaction.date <= end)
        rows = self.db.execute(q.group_by(name)).all()
        return [(n, float(t), int(c)) for n, t, c in rows]
