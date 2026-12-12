from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import Cards, Decks, Page, current_user
from app.schemas.card import CardCreate, CardPublic

router = APIRouter(tags=["cards"], dependencies=[Depends(current_user)])


@router.post("/decks/{deck_id}/cards", status_code=201)
async def create_card(
    deck_id: int, data: CardCreate, decks: Decks, cards: Cards, response: Response
) -> CardPublic:
    if decks.get(deck_id) is None:
        raise HTTPException(404, "колоду не знайдено")
    card = cards.create(deck_id, data)
    response.headers["Location"] = f"/api/v1/cards/{card.id}"
    return CardPublic.model_validate(card)


@router.get("/decks/{deck_id}/cards")
async def list_deck_cards(deck_id: int, decks: Decks, cards: Cards, page: Page) -> list[CardPublic]:
    if decks.get(deck_id) is None:
        raise HTTPException(404, "колоду не знайдено")
    return [CardPublic.model_validate(c) for c in cards.by_deck(deck_id, page.limit, page.offset)]


@router.get("/cards/{card_id}")
async def get_card(card_id: int, cards: Cards) -> CardPublic:
    card = cards.get(card_id)
    if card is None:
        raise HTTPException(404, "картку не знайдено")
    return CardPublic.model_validate(card)
