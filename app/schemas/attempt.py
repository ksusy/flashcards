import base64
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DbId, PageQuery


class AttemptCreate(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"card_id": 1, "correct": True, "response_ms": 2300}]},
    )

    card_id: DbId = Field(examples=[1], description="картка, на яку відповідали; має бути вашою")
    correct: bool = Field(examples=[True], description="чи правильна відповідь")
    # понад 10 хвилин — користувач відволікся, це не час відповіді
    response_ms: int = Field(
        ge=0, le=600_000, examples=[2300], description="час відповіді, мс; не більше 10 хвилин"
    )


class AttemptPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    card_id: int
    user_id: int
    correct: bool
    response_ms: int
    answered_at: datetime = Field(description="коли відповідь записано; ставить сервер")


def encode_cursor(answered_at: datetime, attempt_id: int) -> str:
    raw = f"{answered_at.isoformat()}|{attempt_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    answered_at, attempt_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
    return datetime.fromisoformat(answered_at), int(attempt_id)


class AttemptQuery(PageQuery):
    card_id: DbId | None = Field(None, description="лише спроби цієї картки")
    correct: bool | None = Field(None, description="лише правильні (true) чи помилкові (false)")
    cursor: str | None = Field(
        None,
        max_length=200,
        description="`next_cursor` попередньої сторінки: наступна сторінка без зсуву, однаково "
        "швидко на будь-якій глибині; разом з `offset` не передається",
    )

    @model_validator(mode="after")
    def cursor_is_valid(self) -> Self:
        if self.cursor is None:
            return self
        if self.offset:
            raise ValueError("cursor і offset взаємовиключні")
        try:
            decode_cursor(self.cursor)
        except ValueError as exc:  # binascii.Error, UnicodeDecodeError і розбір — усі ValueError
            raise ValueError(
                "cursor пошкоджено: беріть next_cursor з попередньої відповіді"
            ) from exc
        return self


class DeckStats(BaseModel):
    deck_id: int
    title: str
    answers: int = Field(description="скільки відповідей у журналі за всю історію")
    accuracy: float = Field(description="частка правильних відповідей, 0..1")
    avg_response_ms: float = Field(description="середній час відповіді, мс")
