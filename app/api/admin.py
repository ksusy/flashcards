from fastapi import APIRouter, Depends, Response

from app.api.deps import Cards, Decks, codes, require_admin

# захист на рівні маршрутизатора: новий маршрут тут закритий без жодного слова в підписі
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses=codes(401, 403),
)


@router.delete("/cards/{card_id}", status_code=204, response_class=Response)
async def remove_card(card_id: int, cards: Cards) -> None:
    cards.delete(card_id, None)


@router.delete("/decks/{deck_id}", status_code=204, response_class=Response)
async def remove_deck(deck_id: int, decks: Decks) -> None:
    decks.delete(deck_id, None)
