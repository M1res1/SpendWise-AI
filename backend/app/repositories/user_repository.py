from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def list_all(self, limit: int = 200) -> list[User]:
        return list(self.db.scalars(select(User).order_by(User.id).limit(limit)))

    def create(self, name: str | None, monthly_income: float) -> User:
        user = User(name=name, monthly_income=monthly_income)
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
