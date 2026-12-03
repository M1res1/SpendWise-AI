from sqlalchemy.orm import Session

from app.models import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def create(self, name: str | None, monthly_income: float) -> User:
        user = User(name=name, monthly_income=monthly_income)
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
