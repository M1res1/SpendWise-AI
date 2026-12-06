from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category


class CategoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def all(self) -> list[Category]:
        return list(self.db.scalars(select(Category).order_by(Category.id)))

    def by_name(self, name: str) -> Category | None:
        return self.db.scalar(select(Category).where(Category.name == name))
