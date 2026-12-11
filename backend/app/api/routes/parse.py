from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.parse import ParsedTransaction, ParseTextIn
from app.services.parse_service import ParseService

router = APIRouter(prefix="/parse", tags=["text input"])


@router.post("/text", response_model=ParsedTransaction)
def parse_text(body: ParseTextIn, db: Session = Depends(get_db)):
    """A message -> transaction drafts, one per transaction in it:
    "o'n besh ming so'mga taksida bordim" -> 1, "taksiga 40 ming va tushlikka 60 ming" -> 2.
    Nothing is saved."""
    return ParseService(db).from_text(body.text, body.user_id)
