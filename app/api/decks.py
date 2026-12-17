from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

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
from app.schemas.common import Page
from app.schemas.deck import DeckCreate, DeckListItem, DeckPublic, DeckQuery, DeckUpdate

router = APIRouter(
    prefix="/decks", tags=["decks"], dependencies=[Depends(current_user)], responses=codes(401)
)


@router.get("")
async def list_decks(
    decks: Decks, scope: ReadScope, p: Annotated[DeckQuery, Query()]
) -> Page[DeckListItem]:
    rows, total = await decks.page(scope, p)
    items = [
        DeckListItem(**DeckPublic.model_validate(d).model_dump(), cards_count=n) for d, n in rows
    ]
    return Page[DeckListItem].of(items, total, p)


@router.get("/{deck_id}", responses=codes(404))
async def get_deck(deck_id: PathId, decks: Decks, scope: ReadScope) -> DeckPublic:
    return DeckPublic.model_validate(or_404(await decks.get(deck_id, scope), "колоду"))


@router.post("", status_code=201, responses=codes(409))
async def create_deck(
    data: DeckCreate, decks: Decks, user: CurrentUser, response: Response
) -> DeckPublic:
    deck = await decks.create(user.id, data)
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"
    return DeckPublic.model_validate(deck)


@router.patch("/{deck_id}", responses=codes(400, 404, 409))
async def patch_deck(
    deck_id: PathId, data: DeckUpdate, decks: Decks, user: CurrentUser
) -> DeckPublic:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "порожнє тіло запиту")
    deck = or_404(await decks.get(deck_id, user.id), "колоду")
    return DeckPublic.model_validate(await decks.update(deck, fields))


@router.delete("/{deck_id}", status_code=204, response_class=Response, responses=codes(404))
async def delete_deck(deck_id: PathId, decks: Decks, user: CurrentUser) -> None:
    # повтор теж 204: кінцевий стан той самий — колоди немає
    await decks.delete(deck_id, user.id)
    foreign_404(await decks.get(deck_id, None), "колоду")
