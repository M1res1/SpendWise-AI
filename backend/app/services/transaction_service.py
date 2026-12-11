from datetime import date

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.ml import categorizer
from app.models import Transaction
from app.repositories.category_repository import CategoryRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.transaction import TransactionCreate
from app.services.user_service import UserService


class TransactionService:
    def __init__(self, db: Session):
        self.transactions = TransactionRepository(db)
        self.categories = CategoryRepository(db)
        self.user_service = UserService(db)

    def create(self, data: TransactionCreate) -> Transaction:
        """Save a transaction; if no category was given, the model picks one."""
        self.user_service.get(data.user_id)
        if data.category:
            name, source = data.category, "user"
        else:
            name, source = categorizer.categorize_tx(data.description, data.type), "model"
        tx = Transaction(user_id=data.user_id, date=data.date, amount=data.amount,
                         type=data.type, description=data.description,
                         category=self.categories.by_name(name), category_source=source)
        return self.transactions.add(tx)

    def list_for_user(self, user_id: int, date_from: date | None, date_to: date | None,
             tx_type: str | None, limit: int, offset: int):
        self.user_service.get(user_id)
        check_range(date_from, date_to)
        return self.transactions.list_for_user(user_id, date_from, date_to, tx_type,
                                               limit, offset)

    def delete(self, tx_id: int) -> None:
        tx = self.transactions.get(tx_id)
        if tx is None:
            raise NotFoundError("transaction", tx_id)
        self.transactions.delete(tx)


def check_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise ValidationError("'from' must not be after 'to'")
