from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response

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
from app.core.errors import EmptyUpdate
from app.schemas.common import Page
from app.schemas.deck import DeckCreateV2, DeckListItemV2, DeckQuery, DeckUpdateV2, DeckV2

# названі приклади: два варіанти використання одного маршруту
CREATE_EXAMPLES = {
    "regular": {
        "summary": "Звичайна колода",
        "value": {"title": "Англійська B1", "limits": {"daily_goal": 40, "new_per_day": 10}},
    },
    "review_only": {
        "summary": "Лише повторення, без нових карток",
        "value": {
            "title": "Повторення перед іспитом",
            "limits": {"daily_goal": 100, "new_per_day": 0},
        },
    },
}

# v2 колод: інша форма відповіді, той самий DeckService, що й у v1
router = APIRouter(
    prefix="/decks", tags=["decks_v2"], dependencies=[Depends(current_user)], responses=codes(401)
)


@router.get("", summary="Список колод", description=LIST_DECKS)
async def list_all(
    decks: Decks, scope: ReadScope, p: Annotated[DeckQuery, Query()]
) -> Page[DeckListItemV2]:
    rows, total = await decks.page(scope, p)
    items = [DeckListItemV2(**DeckV2.of(d).model_dump(), cards_count=n) for d, n in rows]
    return Page[DeckListItemV2].of(items, total, p)


@router.get(
    "/{deck_id}",
    summary="Колода за id",
    description="Чужа колода — 404, як неіснуюча; модератор і адмін читають будь-яку.",
    responses=codes(404),
)
async def read(deck_id: PathId, decks: Decks, scope: ReadScope) -> DeckV2:
    return DeckV2.of(or_404(await decks.get(deck_id, scope), "колоду"))


@router.post(
    "", status_code=201, summary="Створити колоду", description=DECK_CREATE, responses=codes(409)
)
async def create(
    data: Annotated[DeckCreateV2, Body(openapi_examples=CREATE_EXAMPLES)],
    decks: Decks,
    user: CurrentUser,
    response: Response,
) -> DeckV2:
    deck = await decks.create(user.id, data.to_v1())
    response.headers["Location"] = f"/api/v2/decks/{deck.id}"
    return DeckV2.of(deck)


@router.patch(
    "/{deck_id}",
    summary="Змінити колоду",
    description=DECK_UPDATE,
    responses=codes(400, 404, 409),
)
async def update(deck_id: PathId, data: DeckUpdateV2, decks: Decks, user: CurrentUser) -> DeckV2:
    fields = data.to_fields()
    if not fields:
        raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
    deck = or_404(await decks.get(deck_id, user.id), "колоду")
    return DeckV2.of(await decks.update(deck, fields))


@router.delete(
    "/{deck_id}",
    status_code=204,
    response_class=Response,
    responses=codes(404),
    summary="Видалити колоду",
    description=DECK_DELETE,
)
async def remove(deck_id: PathId, decks: Decks, user: CurrentUser) -> None:
    await decks.delete(deck_id, user.id)
    foreign_404(await decks.get(deck_id, None), "колоду")
