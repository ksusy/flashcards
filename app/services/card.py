from typing import Any

from app.models import Card, Deck
from app.repositories.card import CardRepo
from app.schemas.card import CardCreate, CardQuery
from app.services.errors import Conflict


def ensure_active(deck: Deck) -> None:
    if deck.archived:
        raise Conflict("колода в архіві: картки й відповіді не змінюються")


class CardService:
    def __init__(self, repo: CardRepo) -> None:
        self.repo = repo

    async def create(self, deck: Deck, data: CardCreate) -> Card:
        ensure_active(deck)
        if not await self.repo.take_slot(deck.id):
            raise Conflict("у колоді немає вільних місць: ліміт карток вичерпано")
        return await self.repo.add(deck.id, data.model_dump())

    async def get(self, card_id: int, owner_id: int | None) -> Card | None:
        return await self.repo.get(card_id, owner_id)

    async def page(self, owner_id: int | None, query: CardQuery) -> tuple[list[Card], int]:
        return await self.repo.page(owner_id, query)

    async def update(self, card: Card, deck: Deck, fields: dict[str, Any]) -> Card:
        ensure_active(deck)
        return await self.repo.update(card, fields)

    async def delete(self, card_id: int, owner_id: int | None) -> None:
        await self.repo.delete(card_id, owner_id)
