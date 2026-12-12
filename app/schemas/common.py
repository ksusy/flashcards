from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field


class Page[T](BaseModel):
    # конверт колекції: у голий масив не покласти total
    items: list[T]
    total: int
    limit: int
    offset: int

    @classmethod
    def of(cls, items: list[Any], total: int, query: "PageQuery") -> Self:
        data = {"items": items, "total": total, "limit": query.limit, "offset": query.offset}
        return cls.model_validate(data, from_attributes=True)


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")  # чужий параметр запиту → 422, а не тиша

    limit: int = Field(20, ge=1, le=100)  # стеля: ?limit=1000000 не читає все сховище
    offset: int = Field(0, ge=0, le=10_000)  # глибше без фільтра ніхто не гортає
