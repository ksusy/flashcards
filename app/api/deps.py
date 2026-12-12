import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request

from app.repositories.attempt import AttemptRepo
from app.repositories.card import CardRepo
from app.repositories.deck import DeckRepo
from app.repositories.memory import Store
from app.services.attempt import AttemptService
from app.services.card import CardService
from app.services.deck import DeckService

log = logging.getLogger("uvicorn.error")


async def get_store(request: Request) -> Store:
    # сховище живе довше за запит: його створює lifespan
    store: Store = request.app.state.store
    return store


StoreDep = Annotated[Store, Depends(get_store)]


async def get_decks(store: StoreDep) -> AsyncIterator[DeckService]:
    try:
        yield DeckService(DeckRepo(store))
    finally:
        # у ЛР4 тут закриватиметься сесія БД; виконується навіть після винятку в обробнику
        log.debug("deck repo released")


async def get_cards(store: StoreDep) -> CardService:
    return CardService(CardRepo(store))


async def get_attempts(store: StoreDep) -> AttemptService:
    return AttemptService(AttemptRepo(store))


async def current_user(
    store: StoreDep, x_user_id: Annotated[int | None, Header()] = None
) -> SimpleNamespace:
    # заглушка до ЛР5: ідентифікатор із заголовка замість токена
    user = store.rows("users").get(x_user_id) if x_user_id else None
    if user is None:
        raise HTTPException(401, "потрібен заголовок X-User-Id відомого користувача")
    return user


CurrentUser = Annotated[SimpleNamespace, Depends(current_user)]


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


def or_404(obj: SimpleNamespace | None, what: str) -> SimpleNamespace:
    # чужий і відсутній об'єкт відповідають однаково: перебір id нічого не розкриває
    if obj is None:
        raise HTTPException(404, f"{what} не знайдено")
    return obj


Decks = Annotated[DeckService, Depends(get_decks)]
Cards = Annotated[CardService, Depends(get_cards)]
Attempts = Annotated[AttemptService, Depends(get_attempts)]
