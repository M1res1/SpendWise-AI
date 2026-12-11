"""First start in Docker: if the database has no users, make the demo dataset and load it.

    python -m app.bootstrap        (run by the Docker image after `alembic upgrade head`)

Does nothing when there is already data, so restarts keep everything users added.
AUTO_SEED=0 turns it off.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import func, select

from app import seed
from app.core.database import SessionLocal
from app.models import User

GENERATOR = Path(__file__).resolve().parents[1] / "demo_data" / "generate.py"


def main() -> None:
    if os.getenv("AUTO_SEED", "1") == "0":
        return
    with SessionLocal() as db:
        if db.scalar(select(func.count(User.id))):
            print("bootstrap: database already has data, nothing to do")
            return
    if not GENERATOR.exists():
        print(f"bootstrap: {GENERATOR} not found, skipping the demo data")
        return
    with tempfile.TemporaryDirectory() as out:
        print("bootstrap: empty database -> generating and loading the demo data (50 users)")
        subprocess.run([sys.executable, str(GENERATOR), "--out", out], check=True)
        seed.main(out)


if __name__ == "__main__":
    main()
