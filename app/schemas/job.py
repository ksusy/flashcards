import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Storable


class GenerateIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"text": "correr — бігти\ncomer — їсти\nvivir — жити"}],
        },
    )

    # 20 тис. символів — розділ підручника; більше — ділити на кілька задач
    text: Annotated[str, Field(min_length=1, max_length=20_000), Storable] = Field(
        description="матеріал: з LLM_API_KEY — довільний текст; "
        "без ключа — рядки «питання — відповідь»"
    )


class JobPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    deck_id: int
    state: str = Field(description="queued → running → done | failed")
    attempts: int
    result: dict[str, Any] | None = Field(description="для done: created і card_ids")
    error: str | None = Field(description="для failed: причина")
    created_at: datetime
    finished_at: datetime | None
