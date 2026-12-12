from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Path

from app.core.db import Session
from app.models import User
from app.repositories.attempt import AttemptRepo
from app.repositories.card import CardRepo
from app.repositories.deck import DeckRepo
from app.schemas.common import MAX_ID
from app.services.attempt import AttemptService
from app.services.card import CardService
from app.services.deck import DeckService

# id у шляху в межах PostgreSQL integer: інакше 500 від драйвера
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]


# усі сервіси запиту працюють в одній сесії, отже в одній транзакції
async def get_decks(session: Session) -> DeckService:
    return DeckService(DeckRepo(session))


async def get_cards(session: Session) -> CardService:
    return CardService(CardRepo(session))


async def get_attempts(session: Session) -> AttemptService:
    return AttemptService(AttemptRepo(session))


async def current_user(
    session: Session, x_user_id: Annotated[int | None, Header(ge=1, le=MAX_ID)] = None
) -> User:
    # заглушка до ЛР5: ідентифікатор із заголовка замість токена
    user = await session.get(User, x_user_id) if x_user_id else None
    if user is None:
        raise HTTPException(401, "потрібен заголовок X-User-Id відомого користувача")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> None:
    if user.role != "admin":
        raise HTTPException(403, "потрібна роль admin")


# коди відмов для responses: документ обіцяє рівно те, що кидають маршрути
ERRORS = {
    400: "порожнє тіло PATCH",
    401: "немає заголовка X-User-Id відомого користувача",
    403: "потрібна роль admin",
    404: "об'єкта немає або він належить іншому користувачу",
    409: "запит суперечить поточному стану (дубль або архівна колода)",
}


def codes(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"description": ERRORS[status]} for status in statuses}


def or_404[T](obj: T | None, what: str) -> T:
    # чужий і відсутній об'єкт відповідають однаково: перебір id нічого не розкриває
    if obj is None:
        raise HTTPException(404, f"{what} не знайдено")
    return obj


Decks = Annotated[DeckService, Depends(get_decks)]
Cards = Annotated[CardService, Depends(get_cards)]
Attempts = Annotated[AttemptService, Depends(get_attempts)]
