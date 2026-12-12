from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DbId, PageQuery


class AttemptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    answered_at: datetime


class AttemptQuery(PageQuery):
    card_id: DbId | None = None
    correct: bool | None = None
