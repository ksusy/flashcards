from types import SimpleNamespace
from typing import Any

from app.repositories.memory import Store


class CardRepo:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows("cards")
        self.store = store

    def add(self, deck_id: int, data: dict[str, Any]) -> SimpleNamespace:
        return self.store.insert("cards", deck_id=deck_id, **data)

    def get(self, card_id: int) -> SimpleNamespace | None:
        return self.rows.get(card_id)

    def by_deck(self, deck_id: int, limit: int, offset: int) -> list[SimpleNamespace]:
        found = [c for c in self.rows.values() if c.deck_id == deck_id]
        return found[offset : offset + limit]

    def delete(self, card_id: int) -> None:
        self.rows.pop(card_id, None)
