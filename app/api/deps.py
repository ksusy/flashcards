import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel

from app.repositories.card import CardRepo
from app.repositories.deck import DeckRepo
from app.repositories.memory import Store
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


async def get_cards(store: StoreDep) -> AsyncIterator[CardService]:
    try:
        yield CardService(CardRepo(store))
    finally:
        log.debug("card repo released")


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


class Pagination(BaseModel):
    limit: int
    offset: int


async def pagination(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    # стеля: глибший зсув без пошуку ніхто не гортає, а для БД (ЛР4) він дорогий
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


Decks = Annotated[DeckService, Depends(get_decks)]
Cards = Annotated[CardService, Depends(get_cards)]
Page = Annotated[Pagination, Depends(pagination)]
