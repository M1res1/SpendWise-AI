"""Load the synthetic dataset (data/users.csv, data/transactions.csv) into the database.

    python data/generate.py                 # from the repo root, makes the CSVs
    cd backend && python -m app.seed ../data   # run after `alembic upgrade head`

Keeps the dataset's user ids, so user 1 in the CSV is user 1 in the API.
Uses the dataset's own category labels (category_source = "dataset").
"""
import csv
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import delete, func, insert, select, text

from app.core.database import SessionLocal
from app.models import Category, Prediction, Transaction, User


def main(data_dir: str = "../data") -> None:
    data = Path(data_dir)
    with SessionLocal() as db:
        cat_ids = {c.name: c.id for c in db.scalars(select(Category))}
        db.execute(delete(Prediction))
        db.execute(delete(Transaction))
        db.execute(delete(User))

        with open(data / "users.csv", encoding="utf-8") as f:
            users = [{"id": int(r["user_id"]),
                      "name": (r.get("name") or "").strip() or f"User {r['user_id']}",
                      "monthly_income": float(r["monthly_income"])} for r in csv.DictReader(f)]
        db.execute(insert(User), users)

        batch = []
        with open(data / "transactions.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                batch.append({
                    "user_id": int(r["user_id"]), "date": date.fromisoformat(r["date"]),
                    "amount": float(r["amount"]), "type": r["type"],
                    "description": r["description"][:500],
                    "category_id": cat_ids.get(r["category"]), "category_source": "dataset",
                })
        for i in range(0, len(batch), 5000):
            db.execute(insert(Transaction), batch[i:i + 5000])

        # ids were inserted by hand: move the Postgres sequences past them
        if db.bind.dialect.name == "postgresql":
            for table in ("users", "transactions"):
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                                f"COALESCE((SELECT MAX(id) FROM {table}), 1))"))
        db.commit()
        n = db.scalar(select(func.count(Transaction.id)))
        print(f"loaded {len(users)} users and {n} transactions")


if __name__ == "__main__":
    main(*sys.argv[1:])
