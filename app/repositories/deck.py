from types import SimpleNamespace
from typing import Any

from app.repositories.memory import Store


class DeckRepo:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows("decks")
        self.store = store

    def add(self, owner_id: int, data: dict[str, Any]) -> SimpleNamespace:
        return self.store.insert("decks", owner_id=owner_id, **data)

    def get(self, deck_id: int) -> SimpleNamespace | None:
        return self.rows.get(deck_id)

    def by_title(self, owner_id: int, title: str) -> SimpleNamespace | None:
        key = title.casefold()
        return next(
            (d for d in self.rows.values() if d.owner_id == owner_id and d.title.casefold() == key),
            None,
        )

    def list(self, q: str | None, limit: int, offset: int) -> list[SimpleNamespace]:
        found = [d for d in self.rows.values() if not q or q.casefold() in d.title.casefold()]
        return found[offset : offset + limit]

    def update(self, deck: SimpleNamespace, fields: dict[str, Any]) -> SimpleNamespace:
        vars(deck).update(fields)
        return deck

    def delete(self, deck_id: int) -> None:
        self.rows.pop(deck_id, None)
        # картки без колоди не мають сенсу: як ON DELETE CASCADE у БД (ЛР4)
        cards = self.store.rows("cards")
        for card_id in [c.id for c in cards.values() if c.deck_id == deck_id]:
            del cards[card_id]
