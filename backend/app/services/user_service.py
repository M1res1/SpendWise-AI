from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import User
from app.repositories.user_repository import UserRepository


class UserService:
    def __init__(self, db: Session):
        self.users = UserRepository(db)

    def create(self, name: str | None, monthly_income: float) -> User:
        return self.users.create(name, monthly_income)

    def list_all(self) -> list[User]:
        return self.users.list_all()

    def get(self, user_id: int) -> User:
        user = self.users.get(user_id)
        if user is None:
            raise NotFoundError("user", user_id)
        return user
