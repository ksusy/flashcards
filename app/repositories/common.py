from sqlalchemy import ColumnElement
from sqlalchemy.orm import InstrumentedAttribute


def owner_is(column: InstrumentedAttribute[int], owner_id: int | None) -> list[ColumnElement[bool]]:
    # умова власника стоїть у самому запиті поруч з умовою на id; None — персонал, без обмеження
    return [] if owner_id is None else [column == owner_id]
