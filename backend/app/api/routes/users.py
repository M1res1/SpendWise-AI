from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.user import UserCreate, UserOut
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, db: Session = Depends(get_db)):
    return UserService(db).create(body.name, body.monthly_income)


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    """Every account, so a client can show a name picker instead of asking for an id."""
    return UserService(db).list_all()


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db)):
    return UserService(db).get(user_id)
