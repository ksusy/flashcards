from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# питання має вміститися на одну сторону картки
Front = Annotated[str, Field(min_length=1, max_length=300, examples=["to run"])]
# відповідь може бути довшою: переклад із прикладом
Back = Annotated[str, Field(min_length=1, max_length=1000, examples=["бігти"])]


class CardCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    front: Front
    back: Back


class CardPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    deck_id: int
    front: str
    back: str
