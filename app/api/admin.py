from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Cards, Decks, require_admin

# захист на рівні маршрутизатора: новий маршрут тут закритий без жодного слова в підписі
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.delete("/cards/{card_id}", status_code=204)
async def remove_card(card_id: int, cards: Cards) -> None:
    if cards.get(card_id) is None:
        raise HTTPException(404, "картку не знайдено")
    cards.delete(card_id)


@router.delete("/decks/{deck_id}", status_code=204)
async def remove_deck(deck_id: int, decks: Decks) -> None:
    if decks.get(deck_id) is None:
        raise HTTPException(404, "колоду не знайдено")
    decks.delete(deck_id)
