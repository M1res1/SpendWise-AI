from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.ml import categorizer, forecaster
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryOut

router = APIRouter(tags=["meta"])


@router.get("/health")
def health():
    """Also says which ML models are active (real model or fallback)."""
    return {"status": "ok", "categorizer": categorizer.active_model(),
            "forecaster": forecaster.active_model()}


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return CategoryRepository(db).all()
