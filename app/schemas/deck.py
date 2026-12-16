import re
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

from app.schemas.common import JsonFloat, PageQuery, Storable

# назва вміщується в один рядок списку колод на телефоні
Title = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        examples=["Іспанська A1"],
        description="назва колоди, унікальна в межах власника",
    ),
    Storable,
]
# опис — абзац, не стаття
Description = Annotated[
    str,
    Field(max_length=500, examples=["Дієслова теперішнього часу"], description="опис колоди"),
    Storable,
]
# 0 означало б «не вчити»; понад 500 повторень на день — помилка вводу
DailyGoal = Annotated[int, Field(ge=1, le=500, description="скільки карток повторювати на день")]
# 0 дозволено: день лише повторень без нових карток
NewPerDay = Annotated[
    int, Field(ge=0, le=100, description="скільки нових карток на день; не більше daily_goal")
]
# довільні налаштування клієнта (тема, голос озвучення); 20 ключів досить, більше — зловживання
PrefKey = Annotated[str, Field(max_length=50), Storable]
PrefValue = Annotated[str, Field(max_length=200), Storable] | int | JsonFloat | bool
Prefs = Annotated[
    dict[PrefKey, PrefValue],
    Field(
        max_length=20,
        examples=[{"theme": "dark"}],
        description="налаштування клієнта: до 20 ключів, значення — рядок, число чи bool",
    ),
]


def squash(value: Any) -> Any:
    # до перевірки меж: "   " стає "", і min_length його відхиляє
    return " ".join(value.split()) if isinstance(value, str) else value


def check_new_within_goal(new_per_day: int | None, daily_goal: int | None) -> None:
    if new_per_day is not None and daily_goal is not None and new_per_day > daily_goal:
        raise ValueError("new_per_day не може перевищувати daily_goal")


def iso_only(value: Any) -> Any:
    # pydantic прийняв би й unix-час (?created_after=0.5), а документ обіцяє дату-час ISO 8601
    if isinstance(value, str) and not re.match(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("очікується дата-час ISO 8601, наприклад 2026-12-01T00:00:00+02:00")
    return value


def reject_null(value: Any) -> Any:
    # пропущене поле лишається None без валідації; явний null затер би обов'язкове поле
    if value is None:
        raise ValueError("null не дозволено: поле можна лише не надсилати")
    return value


class DeckBase(BaseModel):
    title: Title
    description: Description = ""
    daily_goal: DailyGoal = 20
    new_per_day: NewPerDay = 10
    settings: Prefs = {}


class DeckCreate(DeckBase):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "title": "Іспанська A1",
                    "description": "Дієслова теперішнього часу",
                    "daily_goal": 30,
                    "new_per_day": 5,
                    "settings": {"theme": "dark"},
                }
            ]
        },
    )

    _squash_title = field_validator("title", mode="before")(squash)

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckUpdate(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "minProperties": 1,
            "examples": [{"new_per_day": 8}, {"archived": True}],
        },
    )

    title: Title | SkipJsonSchema[None] = None
    description: Description | SkipJsonSchema[None] = None
    daily_goal: DailyGoal | SkipJsonSchema[None] = None
    new_per_day: NewPerDay | SkipJsonSchema[None] = None
    settings: Prefs | SkipJsonSchema[None] = None
    archived: bool | SkipJsonSchema[None] = Field(
        None, description="true — заархівувати, false — повернути з архіву"
    )

    _squash_title = field_validator("title", mode="before")(squash)
    _no_null = field_validator("*")(reject_null)

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        # лише коли надіслано обидва поля; пару «нове + збережене» перевіряє сервіс
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckPublic(DeckBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    archived: bool = Field(description="колода в архіві: картки й відповіді не змінюються")
    card_slots: int = Field(description="скільки карток ще можна додати (ліміт колоди 500)")
    created_at: datetime
    # сумісна зміна ЛР6: нове необов'язкове поле, старі клієнти його просто не читають
    archived_at: datetime | None = Field(None, description="коли заархівовано; null — активна")


class DeckListItem(DeckPublic):
    cards_count: int = Field(description="кількість карток у колоді зараз")


class DeckQuery(PageQuery):
    q: Annotated[str, Storable] | None = Field(
        None, max_length=100, description="підрядок назви, без регістру"
    )
    archived: bool | None = Field(None, description="лише архівні (true) чи лише активні (false)")
    # лише з часовою зоною: локальний час без зони неоднозначний і не порівнюється з UTC
    created_after: Annotated[AwareDatetime, BeforeValidator(iso_only)] | None = Field(
        None,
        description="створені після моменту; обов'язково з часовою зоною",
        examples=["2026-12-01T00:00:00+02:00"],
    )
    sort: Literal["title", "-title", "created_at", "-created_at"] = Field(
        "created_at", description="поле сортування; мінус — спадання; при рівних значеннях — за id"
    )


# ---- v2 (ЛР6): ліміти дня — вкладений об'єкт, замість archived: bool — archived_at ----


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_goal: DailyGoal = 20
    new_per_day: NewPerDay = 10

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class LimitsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"minProperties": 1})

    daily_goal: DailyGoal | SkipJsonSchema[None] = None
    new_per_day: NewPerDay | SkipJsonSchema[None] = None

    _no_null = field_validator("*")(reject_null)

    @model_validator(mode="after")
    def new_within_goal(self) -> Self:
        check_new_within_goal(self.new_per_day, self.daily_goal)
        return self


class DeckCreateV2(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"title": "Іспанська A2", "limits": {"daily_goal": 30, "new_per_day": 5}}]
        },
    )

    title: Title
    description: Description = ""
    limits: Limits = Field(Limits(), description="ліміти дня: ціль і нові картки")
    settings: Prefs = {}

    _squash_title = field_validator("title", mode="before")(squash)

    def to_v1(self) -> DeckCreate:
        # v2 — лише інша форма: правила й сервіс спільні з v1
        flat = self.model_dump(exclude={"limits"}) | self.limits.model_dump()
        return DeckCreate.model_validate(flat)


class DeckUpdateV2(BaseModel):
    # приклад копіюється в curl без правок; tests/test_examples.py тримає його в межах схеми
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "minProperties": 1,
            "examples": [{"limits": {"new_per_day": 8}}, {"archived": True}],
        },
    )

    title: Title | SkipJsonSchema[None] = None
    description: Description | SkipJsonSchema[None] = None
    limits: LimitsPatch | SkipJsonSchema[None] = Field(
        None, description="змінити лише надіслані ліміти дня"
    )
    settings: Prefs | SkipJsonSchema[None] = None
    archived: bool | SkipJsonSchema[None] = Field(
        None, description="true — заархівувати, false — повернути з архіву"
    )

    _squash_title = field_validator("title", mode="before")(squash)
    _no_null = field_validator("*")(reject_null)

    def to_fields(self) -> dict[str, Any]:
        fields = self.model_dump(exclude_unset=True, exclude={"limits"})
        limits = self.limits.model_dump(exclude_unset=True) if self.limits else {}
        return fields | limits


class DeckV2(BaseModel):
    id: int
    owner_id: int
    title: str
    description: str
    limits: Limits
    settings: dict[str, Any]
    archived_at: datetime | None
    card_slots: int = Field(description="скільки карток ще можна додати (ліміт колоди 500)")
    created_at: datetime

    @classmethod
    def of(cls, deck: Any) -> Self:
        v1 = DeckPublic.model_validate(deck)
        limits = Limits(daily_goal=v1.daily_goal, new_per_day=v1.new_per_day)
        flat = v1.model_dump(exclude={"daily_goal", "new_per_day", "archived"})
        return cls(**flat, limits=limits)


class DeckListItemV2(DeckV2):
    cards_count: int = Field(description="кількість карток у колоді зараз")
