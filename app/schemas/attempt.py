from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DbId, PageQuery


class AttemptCreate(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"card_id": 1, "correct": True, "response_ms": 2300}]},
    )

    card_id: DbId = Field(examples=[1])
    correct: bool = Field(examples=[True])
    # понад 10 хвилин — користувач відволікся, це не час відповіді
    response_ms: int = Field(ge=0, le=600_000, examples=[2300])


class AttemptPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    card_id: int
    user_id: int
    correct: bool
    response_ms: int
    answered_at: datetime = Field(description="коли відповідь записано; ставить сервер")


class AttemptQuery(PageQuery):
    card_id: DbId | None = Field(None, description="лише спроби цієї картки")
    correct: bool | None = Field(None, description="лише правильні (true) чи помилкові (false)")


class DeckStats(BaseModel):
    deck_id: int
    title: str
    answers: int = Field(description="скільки відповідей у журналі за всю історію")
    accuracy: float = Field(description="частка правильних відповідей, 0..1")
    avg_response_ms: float = Field(description="середній час відповіді, мс")
