import logging
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deck_docs import DECK_CREATE, DECK_DELETE, DECK_UPDATE, LIST_DECKS
from app.api.deps import (
    CurrentUser,
    Decks,
    PathId,
    ReadScope,
    codes,
    current_user,
    foreign_404,
    or_404,
)
from app.core.config import settings
from app.core.errors import EmptyUpdate, Gone
from app.schemas.common import Page
from app.schemas.deck import DeckCreate, DeckListItem, DeckPublic, DeckQuery, DeckUpdate

log = logging.getLogger("uvicorn.error")
# інструкція переходу з v1 на v2 — розділ контракту в репозиторії
DOCS = "https://github.com/ksusy/flashcards/blob/lab-06/docs/api-contract.md#версія-2-колод-лр6"


async def sunset(request: Request, response: Response, user: CurrentUser) -> None:
    # v1 колод застаріла: до дати — заголовки RFC 8594, після — 410 з адресою наступника
    successor = request.url.path.replace("/api/v1/", "/api/v2/", 1)
    if datetime.now(UTC) >= settings.v1_decks_sunset:
        date = settings.v1_decks_sunset.date()
        raise Gone(
            f"/api/v1/decks вимкнено {date}; перейдіть на v2", successor=successor, docs=DOCS
        )
    response.headers["Deprecation"] = "true"
    response.headers["Sunset"] = format_datetime(settings.v1_decks_sunset, usegmt=True)
    response.headers["Link"] = f'<{successor}>; rel="successor-version"'
    # метрика звернень до v1 за клієнтами: хто ще не переїхав (план виведення у звіті ЛР6)
    agent = request.headers.get("user-agent", "-")
    log.info("v1_decks_call user=%s agent=%s %s", user.id, agent, request.url.path)


router = APIRouter(
    prefix="/decks",
    tags=["decks"],
    dependencies=[Depends(current_user), Depends(sunset)],
    responses=codes(401, 410),
    deprecated=True,
)


@router.get("", summary="Список колод (v1)", description=LIST_DECKS)
async def list_all(
    decks: Decks, scope: ReadScope, p: Annotated[DeckQuery, Query()]
) -> Page[DeckListItem]:
    rows, total = await decks.page(scope, p)
    items = [
        DeckListItem(**DeckPublic.model_validate(d).model_dump(), cards_count=n) for d, n in rows
    ]
    return Page[DeckListItem].of(items, total, p)


@router.get(
    "/{deck_id}",
    summary="Колода за id (v1)",
    description="Чужа колода — 404, як неіснуюча; модератор і адмін читають будь-яку.",
    responses=codes(404),
)
async def read(deck_id: PathId, decks: Decks, scope: ReadScope) -> DeckPublic:
    return DeckPublic.model_validate(or_404(await decks.get(deck_id, scope), "колоду"))


@router.post(
    "",
    status_code=201,
    summary="Створити колоду (v1)",
    description=DECK_CREATE,
    responses=codes(409),
)
async def create(
    data: DeckCreate, decks: Decks, user: CurrentUser, response: Response
) -> DeckPublic:
    deck = await decks.create(user.id, data)
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"
    return DeckPublic.model_validate(deck)


@router.patch(
    "/{deck_id}",
    summary="Змінити колоду (v1)",
    description=DECK_UPDATE,
    responses=codes(400, 404, 409),
)
async def update(deck_id: PathId, data: DeckUpdate, decks: Decks, user: CurrentUser) -> DeckPublic:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
    deck = or_404(await decks.get(deck_id, user.id), "колоду")
    return DeckPublic.model_validate(await decks.update(deck, fields))


@router.delete(
    "/{deck_id}",
    status_code=204,
    response_class=Response,
    responses=codes(404),
    summary="Видалити колоду (v1)",
    description=DECK_DELETE,
)
async def remove(deck_id: PathId, decks: Decks, user: CurrentUser) -> None:
    # повтор теж 204: кінцевий стан той самий — колоди немає
    await decks.delete(deck_id, user.id)
    foreign_404(await decks.get(deck_id, None), "колоду")
