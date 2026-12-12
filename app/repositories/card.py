from types import SimpleNamespace
from typing import Any

from app.repositories.memory import Store
from app.schemas.card import CardQuery


class CardRepo:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows("cards")
        self.decks = store.rows("decks")
        self.store = store

    def add(self, deck_id: int, data: dict[str, Any]) -> SimpleNamespace:
        return self.store.insert("cards", deck_id=deck_id, **data)

    def _owned(self, card: SimpleNamespace | None, owner_id: int | None) -> bool:
        deck = self.decks.get(card.deck_id) if card else None
        return deck is not None and owner_id in (None, deck.owner_id)

    def get(self, card_id: int, owner_id: int) -> SimpleNamespace | None:
        card = self.rows.get(card_id)
        return card if self._owned(card, owner_id) else None

    def by_front(self, deck_id: int, front: str) -> SimpleNamespace | None:
        return next(
            (c for c in self.rows.values() if c.deck_id == deck_id and c.front == front), None
        )

    def page(self, owner_id: int, p: CardQuery) -> tuple[list[SimpleNamespace], int]:
        found = [
            c
            for c in self.rows.values()
            if self._owned(c, owner_id) and (p.deck_id is None or c.deck_id == p.deck_id)
        ]
        found.sort(key=lambda c: c.id)
        return found[p.offset : p.offset + p.limit], len(found)

    def update(self, card: SimpleNamespace, fields: dict[str, Any]) -> SimpleNamespace:
        vars(card).update(fields)
        return card

    def delete(self, card_id: int, owner_id: int | None) -> None:
        if self._owned(self.rows.get(card_id), owner_id):
            del self.rows[card_id]
