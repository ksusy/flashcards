from typing import Any

from app.core.errors import GoalExceeded
from app.models import Deck
from app.repositories.cache import StatsCache
from app.repositories.deck import DeckRepo
from app.schemas.deck import DeckCreate, DeckQuery, check_new_within_goal


class DeckService:
    def __init__(self, repo: DeckRepo, cache: StatsCache) -> None:
        self.repo = repo
        self.cache = cache

    async def create(self, owner_id: int, data: DeckCreate) -> Deck:
        # дубль назви ловить унікальний індекс: перевірка перед записом мала б гонку
        return await self.repo.add(owner_id, data.model_dump())

    async def get(self, deck_id: int, owner_id: int | None) -> Deck | None:
        return await self.repo.get(deck_id, owner_id)

    async def page(
        self, owner_id: int | None, query: DeckQuery
    ) -> tuple[list[tuple[Deck, int]], int]:
        return await self.repo.page(owner_id, query)

    async def update(self, deck: Deck, fields: dict[str, Any]) -> Deck:
        new, goal = (
            fields.get("new_per_day", deck.new_per_day),
            fields.get("daily_goal", deck.daily_goal),
        )
        try:
            # правило двох полів, коли одне з них уже збережене
            check_new_within_goal(new, goal)
        except ValueError as exc:
            raise GoalExceeded(str(exc), new_per_day=new, daily_goal=goal) from exc
        updated = await self.repo.update(deck, fields)
        await self.cache.drop(deck.owner_id)  # назва колоди є в статистиці — знецінення тут
        return updated

    async def delete(self, deck_id: int, owner_id: int | None) -> None:
        await self.repo.delete(deck_id, owner_id)
        if owner_id is not None:  # модерація (None) рідкісна: статистику власника оновить TTL
            await self.cache.drop(owner_id)
