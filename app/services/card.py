from types import SimpleNamespace

from app.repositories.card import CardRepo
from app.schemas.card import CardCreate


class CardService:
    def __init__(self, repo: CardRepo) -> None:
        self.repo = repo

    def create(self, deck_id: int, data: CardCreate) -> SimpleNamespace:
        return self.repo.add(deck_id, data.model_dump())

    def get(self, card_id: int) -> SimpleNamespace | None:
        return self.repo.get(card_id)

    def by_deck(self, deck_id: int, limit: int, offset: int) -> list[SimpleNamespace]:
        return self.repo.by_deck(deck_id, limit, offset)

    def delete(self, card_id: int) -> None:
        self.repo.delete(card_id)
