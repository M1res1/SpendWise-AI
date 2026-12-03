from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.category import Category
from app.models.user import User


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"),
                                         nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False)  # expense | income
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    # where the category came from: "user", "model" (categorize()) or "dataset"
    category_source: Mapped[str] = mapped_column(String(10), nullable=False, default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now())

    user: Mapped[User] = relationship(back_populates="transactions")
    category: Mapped[Category | None] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_transactions_amount_pos"),
        CheckConstraint("type IN ('expense', 'income')", name="ck_transactions_type"),
        Index("ix_transactions_user_date", "user_id", "date"),
    )
