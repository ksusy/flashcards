from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from app.repositories.memory import Store
from app.schemas.deck import DeckQuery

# білий список сортувань: клієнт обирає ключ, а не колонку
SORTS: dict[str, Callable[[SimpleNamespace], Any]] = {
    "title": lambda d: d.title.casefold(),
    "created_at": lambda d: d.created_at,
}


class DeckRepo:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows("decks")
        self.store = store

    def add(self, owner_id: int, data: dict[str, Any]) -> SimpleNamespace:
        return self.store.insert("decks", owner_id=owner_id, archived=False, **data)

    def get(self, deck_id: int, owner_id: int) -> SimpleNamespace | None:
        # умова власника разом з умовою на id: чужа колода не відрізняється від відсутньої
        deck = self.rows.get(deck_id)
        return deck if deck and deck.owner_id == owner_id else None

    def by_title(self, owner_id: int, title: str) -> SimpleNamespace | None:
        key = title.casefold()
        return next(
            (d for d in self.rows.values() if d.owner_id == owner_id and d.title.casefold() == key),
            None,
        )

    def page(self, owner_id: int, p: DeckQuery) -> tuple[list[SimpleNamespace], int]:
        found = [
            d
            for d in self.rows.values()
            if d.owner_id == owner_id
            and (p.q is None or p.q.casefold() in d.title.casefold())
            and (p.archived is None or d.archived == p.archived)
            and (p.created_after is None or d.created_at > p.created_after)
        ]
        key = SORTS[p.sort.lstrip("-")]
        # id у хвості ключа: стабільний порядок для однакових значень
        found.sort(key=lambda d: (key(d), d.id), reverse=p.sort.startswith("-"))
        return found[p.offset : p.offset + p.limit], len(found)

    def update(self, deck: SimpleNamespace, fields: dict[str, Any]) -> SimpleNamespace:
        vars(deck).update(fields)
        return deck

    def delete(self, deck_id: int, owner_id: int | None) -> None:
        # owner_id=None — модерація: будь-яка колода
        deck = self.rows.get(deck_id)
        if deck and owner_id in (None, deck.owner_id):
            del self.rows[deck_id]
            # картки без колоди не мають сенсу: як ON DELETE CASCADE у БД (ЛР4)
            cards = self.store.rows("cards")
            for card_id in [c.id for c in cards.values() if c.deck_id == deck_id]:
                del cards[card_id]
