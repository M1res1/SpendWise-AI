from datetime import date

from sqlalchemy.orm import Session

from app.ml import categorizer
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.parse import ParsedItem, ParsedTransaction
from app.services.entry_parser import parse_entries
from app.services.user_service import UserService


class ParseService:
    """Free text -> transaction drafts: our rule parser (split into transactions, amount,
    type, date), then the categorizer model (category) for each one."""

    def __init__(self, db: Session):
        self.transactions = TransactionRepository(db)
        self.user_service = UserService(db)

    def _today(self, user_id: int | None) -> date:
        if user_id is None:
            return date.today()
        self.user_service.get(user_id)
        return self.transactions.last_date(user_id) or date.today()

    def from_text(self, text: str, user_id: int | None) -> ParsedTransaction:
        # tidy spaces but keep new lines: one line per transaction is a common way to type it
        text = "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())
        items = []
        for e in parse_entries(text, self._today(user_id)):
            description = e.text[:1].upper() + e.text[1:]
            category = categorizer.categorize_tx(e.text, e.type) if e.ok else None
            items.append(ParsedItem(
                text=e.text, ok=e.ok, message=e.message, amount=e.amount, currency=e.currency,
                type=e.type, date=e.date, category=category, description=description[:500]))
        return ParsedTransaction(**{**items[0].model_dump(), "text": text}, items=items)
