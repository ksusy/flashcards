from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.schemas.common import DbId, PageQuery, Storable

# питання має вміститися на одну сторону картки
Front = Annotated[
    str,
    Field(
        min_length=1,
        max_length=300,
        examples=["to run"],
        description="питання; унікальне в межах колоди",
    ),
    Storable,
]
# відповідь може бути довшою: переклад із прикладом
Back = Annotated[
    str,
    Field(min_length=1, max_length=1000, examples=["бігти"], description="відповідь"),
    Storable,
]


class CardCreate(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"front": "correr", "back": "бігти"}]},
    )

    front: Front
    back: Back


class CardUpdate(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"minProperties": 1, "examples": [{"back": "бігати; бігти"}]},
    )

    front: Front | SkipJsonSchema[None] = None
    back: Back | SkipJsonSchema[None] = None

    @field_validator("*")
    @classmethod
    def no_null(cls, value: Any) -> Any:
        # явний null затер би обов'язкове поле
        if value is None:
            raise ValueError("null не дозволено: поле можна лише не надсилати")
        return value


class CardPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    deck_id: int
    front: str
    back: str
    created_at: datetime | None = None  # сумісна зміна v1 (ЛР6): нове необов'язкове поле


class CardQuery(PageQuery):
    deck_id: DbId | None = Field(None, description="лише картки цієї колоди")


class Definition(BaseModel):
    word: str = Field(description="слово з картки (front)")
    definition: str | None = Field(
        description="визначення англійською; null — слова немає в словнику"
    )
