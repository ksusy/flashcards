from types import SimpleNamespace
from typing import Any

from app.repositories.deck import DeckRepo
from app.schemas.deck import DeckCreate, DeckQuery, check_new_within_goal
from app.services.errors import Conflict


class DeckService:
    def __init__(self, repo: DeckRepo) -> None:
        self.repo = repo

    def create(self, owner_id: int, data: DeckCreate) -> SimpleNamespace:
        if self.repo.by_title(owner_id, data.title):
            raise Conflict("колода з такою назвою вже є")
        return self.repo.add(owner_id, data.model_dump())

    def get(self, deck_id: int, owner_id: int) -> SimpleNamespace | None:
        return self.repo.get(deck_id, owner_id)

    def page(self, owner_id: int, query: DeckQuery) -> tuple[list[SimpleNamespace], int]:
        return self.repo.page(owner_id, query)

    def update(self, deck: SimpleNamespace, fields: dict[str, Any]) -> SimpleNamespace:
        title = fields.get("title")
        if title and (other := self.repo.by_title(deck.owner_id, title)) and other.id != deck.id:
            raise Conflict("колода з такою назвою вже є")
        merged = {**vars(deck), **fields}
        try:
            # правило двох полів, коли одне з них уже збережене
            check_new_within_goal(merged["new_per_day"], merged["daily_goal"])
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
        return self.repo.update(deck, fields)

    def delete(self, deck_id: int, owner_id: int | None) -> None:
        self.repo.delete(deck_id, owner_id)
