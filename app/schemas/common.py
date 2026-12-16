from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

# межа PostgreSQL integer: більший id дав би помилку драйвера і 500 замість 422
MAX_ID = 2_147_483_647
DbId = Annotated[int, Field(ge=1, le=MAX_ID)]


def storable(value: str) -> str:
    # PostgreSQL не зберігає \x00, самотній сурогат не кодується в UTF-8: інакше 500 від драйвера
    if "\x00" in value:
        raise ValueError("рядок містить символ \\x00")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("рядок містить некоректний символ Юнікоду") from exc
    return value


# рядок, який база здатна зберегти або порівняти (знахідка прогону schemathesis)
Storable = AfterValidator(storable)
# JSON допускає числа без NaN і нескінченностей — інакше JSONB відхилить їх з 500
JsonFloat = Annotated[float, Field(allow_inf_nan=False)]


class Page[T](BaseModel):
    # конверт колекції: у голий масив не покласти total
    items: list[T]
    total: int
    limit: int
    offset: int
    # ЛР9, сумісно: нове необов'язкове поле; заповнене лише там, де є курсор (журнал спроб)
    next_cursor: str | None = Field(None, description="курсор наступної сторінки; null — кінець")

    @classmethod
    def of(cls, items: list[Any], total: int, query: "PageQuery") -> Self:
        data = {"items": items, "total": total, "limit": query.limit, "offset": query.offset}
        return cls.model_validate(data, from_attributes=True)


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")  # чужий параметр запиту → 422, а не тиша

    # стеля: ?limit=1000000 не читає все сховище
    limit: int = Field(20, ge=1, le=100, description="скільки елементів повернути, стеля 100")
    # глибше без фільтра ніхто не гортає
    offset: int = Field(0, ge=0, le=10_000, description="скільки пропустити від початку, до 10000")
