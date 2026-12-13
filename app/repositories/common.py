from collections.abc import Callable

from sqlalchemy import ColumnElement
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.errors import AppError, Duplicate, GoalExceeded


def owner_is(column: InstrumentedAttribute[int], owner_id: int | None) -> list[ColumnElement[bool]]:
    # умова власника стоїть у самому запиті поруч з умовою на id; None — персонал, без обмеження
    return [] if owner_id is None else [column == owner_id]


# порушене обмеження бази -> вид помилки з каталогу; невідоме лишається IntegrityError (500)
CONSTRAINTS: dict[str, Callable[[], AppError]] = {
    "uq_users_email": lambda: Duplicate("акаунт з такою поштою вже є", field="email"),
    "uq_decks_owner_title": lambda: Duplicate("колода з такою назвою вже є", field="title"),
    "uq_cards_deck_front": lambda: Duplicate(
        "у колоді вже є картка з таким питанням", field="front"
    ),
    "ck_decks_new_within_goal": lambda: GoalExceeded("new_per_day не може перевищувати daily_goal"),
}


async def flush(session: AsyncSession) -> None:
    # SQL іде тут, а не на COMMIT: порушення обмеження стає 409 до відповіді
    try:
        await session.flush()
    except IntegrityError as exc:
        name = getattr(getattr(exc.orig, "__cause__", None), "constraint_name", None)
        if name not in CONSTRAINTS:
            raise
        raise CONSTRAINTS[name]() from exc
