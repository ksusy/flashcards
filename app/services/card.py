from typing import Any

from app.core.errors import DeckArchived, NoCardSlots
from app.models import Card, Deck
from app.models.deck import CARD_SLOTS
from app.repositories.cache import StatsCache
from app.repositories.card import CardRepo
from app.schemas.card import CardCreate, CardQuery


def ensure_active(deck: Deck) -> None:
    if deck.archived:
        raise DeckArchived(
            f"колода {deck.id} в архіві: картки й відповіді не змінюються", deck_id=deck.id
        )


class CardService:
    def __init__(self, repo: CardRepo, cache: StatsCache) -> None:
        self.repo = repo
        self.cache = cache

    async def create(self, deck: Deck, data: CardCreate) -> Card:
        ensure_active(deck)
        if not await self.repo.take_slot(deck.id):
            raise NoCardSlots(
                f"у колоді {deck.id} уже {CARD_SLOTS} карток", deck_id=deck.id, limit=CARD_SLOTS
            )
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
        if owner_id is not None:
            await self.cache.drop(owner_id)
