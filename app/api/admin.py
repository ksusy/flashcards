from fastapi import APIRouter, Depends, Response

from app.api.deps import Cards, Decks, PathId, codes, require_role
from app.models import Role

# захист на рівні маршрутизатора: новий маршрут тут закритий без жодного слова в підписі
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_role(Role.admin))],
    responses=codes(401, 403),
)


@router.delete(
    "/cards/{card_id}",
    status_code=204,
    response_class=Response,
    summary="Вилучити будь-яку картку",
    description="Без умови власника; повтор — 204. Повертає місце в `card_slots` колоди.",
)
async def remove_card(card_id: PathId, cards: Cards) -> None:
    await cards.delete(card_id, None)


@router.delete(
    "/decks/{deck_id}",
    status_code=204,
    response_class=Response,
    summary="Вилучити будь-яку колоду",
    description="Без умови власника, разом із картками й спробами; повтор — 204.",
)
async def remove_deck(deck_id: PathId, decks: Decks) -> None:
    await decks.delete(deck_id, None)
