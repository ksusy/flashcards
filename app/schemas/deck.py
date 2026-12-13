from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.common import PageQuery

# назва вміщується в один рядок списку колод на телефоні
Title = Annotated[str, Field(min_length=1, max_length=100, examples=["Іспанська A1"])]
# опис — абзац, не стаття
Description = Annotated[str, Field(max_length=500, examples=["Дієслова теперішнього часу"])]
# 0 означало б «не вчити»; понад 500 повторень на день — помилка вводу
DailyGoal = Annotated[int, Field(ge=1, le=500)]
# 0 дозволено: день лише повторень без нових карток
NewPerDay = Annotated[int, Field(ge=0, le=100)]
# довільні налаштування клієнта (тема, голос озвучення); 20 ключів досить, більше — зловживання
Prefs = Annotated[
    dict[str, str | int | float | bool], Field(max_length=20, examples=[{"theme": "dark"}])
]


def squash(value: Any) -> Any:
    # до перевірки меж: "   " стає "", і min_length його відхиляє
    return " ".join(value.split()) if isinstance(value, str) else value


def check_new_within_goal(new_per_day: int | None, daily_goal: int | None) -> None:
    if new_per_day is not None and daily_goal is not None and new_per_day > daily_goal:
        raise ValueError("new_per_day не може перевищувати daily_goal")


class DeckBase(BaseModel):
    title: Title
    description: Description = ""
    daily_goal: DailyGoal = 20
    new_per_day: NewPerDay = 10
    settings: Prefs = {}


class DeckCreate(DeckBase):
    model_config = ConfigDict(extra="forbid")

    _squash_title = field_validator("title", mode="before")(squash)

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    daily_goal: DailyGoal | None = None
    new_per_day: NewPerDay | None = None
    settings: Prefs | None = None
    archived: bool | None = None

    _squash_title = field_validator("title", mode="before")(squash)

    @field_validator("*")
    @classmethod
    def no_null(cls, value: Any) -> Any:
        # пропущене поле лишається None без валідації; явний null затер би обов'язкове поле
        if value is None:
            raise ValueError("null не дозволено: поле можна лише не надсилати")
        return value

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        # лише коли надіслано обидва поля; пару «нове + збережене» перевіряє сервіс
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckPublic(DeckBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    archived: bool
    card_slots: int
    created_at: datetime
    # сумісна зміна ЛР6: нове необов'язкове поле, старі клієнти його просто не читають
    archived_at: datetime | None = None


class DeckListItem(DeckPublic):
    cards_count: int


class DeckQuery(PageQuery):
    q: str | None = Field(None, max_length=100, description="підрядок назви, без регістру")
    archived: bool | None = None
    # лише з часовою зоною: локальний час без зони неоднозначний і не порівнюється з UTC
    created_after: AwareDatetime | None = None
    sort: Literal["title", "-title", "created_at", "-created_at"] = "created_at"
