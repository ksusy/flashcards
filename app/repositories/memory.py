from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any


@dataclass
class Store:
    # shortcut: сховище в пам'яті процесу, у кожного воркера своє; замінюється БД у ЛР4
    tables: dict[str, dict[int, SimpleNamespace]] = field(default_factory=dict)
    last_ids: dict[str, int] = field(default_factory=dict)

    def insert(self, table: str, **data: Any) -> SimpleNamespace:
        row_id = self.last_ids[table] = self.last_ids.get(table, 0) + 1
        row = SimpleNamespace(id=row_id, created_at=datetime.now(UTC), **data)
        self.rows(table)[row.id] = row
        return row

    def rows(self, table: str) -> dict[int, SimpleNamespace]:
        return self.tables.setdefault(table, {})


def seeded_store() -> Store:
    # заглушка користувачів до ЛР5: 1 — адміністратор, 2 і 3 — звичайні
    store = Store()
    store.insert("users", email="admin@example.com", role="admin")
    store.insert("users", email="ann@example.com", role="user")
    store.insert("users", email="bob@example.com", role="user")
    return store
