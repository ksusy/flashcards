from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.deps import CurrentUser, Decks, Page, current_user
from app.schemas.deck import DeckCreate, DeckPublic, DeckUpdate
from app.services.errors import Conflict

# усі маршрути колод вимагають користувача; значення беруть лише ті, кому воно потрібне
router = APIRouter(prefix="/decks", tags=["decks"], dependencies=[Depends(current_user)])


@router.get("")
async def list_decks(
    decks: Decks, page: Page, q: Annotated[str | None, Query(max_length=100)] = None
) -> list[DeckPublic]:
    return [DeckPublic.model_validate(d) for d in decks.list(q, page.limit, page.offset)]


@router.get("/{deck_id}")
async def get_deck(deck_id: int, decks: Decks) -> DeckPublic:
    deck = decks.get(deck_id)
    if deck is None:
        raise HTTPException(404, "колоду не знайдено")
    return DeckPublic.model_validate(deck)


@router.post("", status_code=201)
async def create_deck(
    data: DeckCreate, decks: Decks, user: CurrentUser, response: Response
) -> DeckPublic:
    try:
        deck = decks.create(user.id, data)
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    response.headers["Location"] = f"/api/v1/decks/{deck.id}"
    return DeckPublic.model_validate(deck)


@router.patch("/{deck_id}")
async def patch_deck(deck_id: int, data: DeckUpdate, decks: Decks) -> DeckPublic:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "порожнє тіло запиту")
    deck = decks.get(deck_id)
    if deck is None:
        raise HTTPException(404, "колоду не знайдено")
    try:
        return DeckPublic.model_validate(decks.update(deck, fields))
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete("/{deck_id}", status_code=204)
async def delete_deck(deck_id: int, decks: Decks) -> None:
    if decks.get(deck_id) is None:
        raise HTTPException(404, "колоду не знайдено")
    decks.delete(deck_id)
