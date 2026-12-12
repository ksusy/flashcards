from types import SimpleNamespace
from typing import Any

from app.repositories.card import CardRepo
from app.schemas.card import CardCreate, CardQuery
from app.services.errors import Conflict


def ensure_active(deck: SimpleNamespace) -> None:
    if deck.archived:
        raise Conflict("колода в архіві: картки й відповіді не змінюються")


class CardService:
    def __init__(self, repo: CardRepo) -> None:
        self.repo = repo

    def _ensure_unique(self, deck_id: int, front: str, card_id: int | None = None) -> None:
        other = self.repo.by_front(deck_id, front)
        if other and other.id != card_id:
            raise Conflict("у колоді вже є картка з таким питанням")

    def create(self, deck: SimpleNamespace, data: CardCreate) -> SimpleNamespace:
        ensure_active(deck)
        self._ensure_unique(deck.id, data.front)
        return self.repo.add(deck.id, data.model_dump())

    def get(self, card_id: int, owner_id: int) -> SimpleNamespace | None:
        return self.repo.get(card_id, owner_id)

    def page(self, owner_id: int, query: CardQuery) -> tuple[list[SimpleNamespace], int]:
        return self.repo.page(owner_id, query)

    def update(
        self, card: SimpleNamespace, deck: SimpleNamespace, fields: dict[str, Any]
    ) -> SimpleNamespace:
        ensure_active(deck)
        if "front" in fields:
            self._ensure_unique(card.deck_id, fields["front"], card.id)
        return self.repo.update(card, fields)

    def delete(self, card_id: int, owner_id: int | None) -> None:
        self.repo.delete(card_id, owner_id)
