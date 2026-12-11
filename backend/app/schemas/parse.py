from datetime import date as Date

from pydantic import BaseModel, Field

from app.schemas.common import TxType


class ParseTextIn(BaseModel):
    text: str = Field(..., max_length=500, examples=["taksiga 40 ming va tushlikka 60 ming ketdi"])
    user_id: int | None = Field(
        None, description="If given, 'today' is this user's last transaction date "
                          "(same rule as forecasts); otherwise the real today.")


class ParsedItem(BaseModel):
    """One transaction draft."""
    text: str = Field(..., description="The part of the message it was read from")
    ok: bool = Field(..., description="False if no amount in so'm was found")
    message: str | None = Field(None, description="Why ok is False (Uzbek, show it to the user)")
    amount: float | None
    currency: str | None
    type: TxType
    date: Date
    category: str | None
    description: str


class ParsedTransaction(ParsedItem):
    """Transaction drafts read from one message. Nothing is saved: send each ok item to
    POST /transactions (after the user confirms it).

    `items` has one draft per transaction ("taksiga 40 ming va tushlikka 60 ming" -> 2).
    The top-level fields repeat the first item, except `text`, which is the whole message."""
    text: str = Field(..., description="The whole message")
    items: list[ParsedItem]
