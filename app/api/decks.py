from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.deps import CurrentUser, Decks, codes, current_user, or_404
from app.schemas.common import Page
from app.schemas.deck import DeckCreate, DeckPublic, DeckQuery, DeckUpdate

router = APIRouter(
    prefix="/decks", tags=["decks"], dependencies=[Depends(current_user)], responses=codes(401)
)


@router.get("")
async def list_decks(
    decks: Decks, user: CurrentUser, p: Annotated[DeckQuery, Query()]
) -> Page[DeckPublic]:
    return Page[DeckPublic].of(*decks.page(user.id, p), p)


@router.get("/{deck_id}", responses=codes(404))
async def get_deck(deck_id: int, decks: Decks, user: CurrentUser) -> DeckPublic:
    return DeckPublic.model_validate(or_404(decks.get(deck_id, user.id), "колоду"))


@router.post("", status_code=201, responses=codes(409))
async def create_deck(
    data: DeckCreate, decks: Decks, user: CurrentUser, response: Response
) -> DeckPublic:
    deck = decks.create(user.id, data)
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"
    return DeckPublic.model_validate(deck)


@router.patch("/{deck_id}", responses=codes(400, 404, 409))
async def patch_deck(deck_id: int, data: DeckUpdate, decks: Decks, user: CurrentUser) -> DeckPublic:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "порожнє тіло запиту")
    deck = or_404(decks.get(deck_id, user.id), "колоду")
    return DeckPublic.model_validate(decks.update(deck, fields))


@router.delete("/{deck_id}", status_code=204, response_class=Response)
async def delete_deck(deck_id: int, decks: Decks, user: CurrentUser) -> None:
    # повтор теж 204: кінцевий стан той самий — колоди немає
    decks.delete(deck_id, user.id)
