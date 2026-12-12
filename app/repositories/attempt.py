from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from app.repositories.memory import Store
from app.schemas.attempt import AttemptQuery


class AttemptRepo:
    def __init__(self, store: Store) -> None:
        self.rows = store.rows("attempts")
        self.store = store

    def add(self, user_id: int, key: str | None, data: dict[str, Any]) -> SimpleNamespace:
        now = datetime.now(UTC)
        return self.store.insert(
            "attempts", user_id=user_id, idempotency_key=key, answered_at=now, **data
        )

    def by_key(self, user_id: int, key: str) -> SimpleNamespace | None:
        # shortcut: пошук перебором, у ЛР4 — унікальний індекс (user_id, idempotency_key)
        return next(
            (a for a in self.rows.values() if a.user_id == user_id and a.idempotency_key == key),
            None,
        )

    def get(self, attempt_id: int, user_id: int) -> SimpleNamespace | None:
        attempt = self.rows.get(attempt_id)
        return attempt if attempt and attempt.user_id == user_id else None

    def page(self, user_id: int, p: AttemptQuery) -> tuple[list[SimpleNamespace], int]:
        found = [
            a
            for a in self.rows.values()
            if a.user_id == user_id
            and (p.card_id is None or a.card_id == p.card_id)
            and (p.correct is None or a.correct == p.correct)
        ]
        found.sort(key=lambda a: a.id, reverse=True)  # новіші спершу
        return found[p.offset : p.offset + p.limit], len(found)
