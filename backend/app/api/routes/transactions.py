from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Transaction
from app.schemas.transaction import TransactionCreate, TransactionList, TransactionOut
from app.services.transaction_service import TransactionService

router = APIRouter(prefix="/transactions", tags=["transactions"])


def to_out(tx: Transaction) -> TransactionOut:
    return TransactionOut(
        id=tx.id, user_id=tx.user_id, date=tx.date, amount=float(tx.amount), type=tx.type,
        description=tx.description, category=tx.category.name if tx.category else None,
        category_source=tx.category_source)


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(body: TransactionCreate, db: Session = Depends(get_db)):
    """Add a transaction. If `category` is empty, the categorizer model picks one."""
    return to_out(TransactionService(db).create(body))


@router.get("", response_model=TransactionList)
def list_transactions(
    user_id: int,
    date_from: date | None = Query(None, alias="from", description="YYYY-MM-DD, inclusive"),
    date_to: date | None = Query(None, alias="to", description="YYYY-MM-DD, inclusive"),
    type: str | None = Query(None, pattern="^(expense|income)$"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Transactions of one user, newest first."""
    total, rows = TransactionService(db).list_for_user(user_id, date_from, date_to, type,
                                                       limit, offset)
    return TransactionList(total=total, items=[to_out(t) for t in rows])


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, db: Session = Depends(get_db)):
    TransactionService(db).delete(tx_id)
