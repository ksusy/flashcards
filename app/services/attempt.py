from typing import Any

import structlog

from app.core.errors import KeyReused
from app.models import Attempt, Deck
from app.repositories.attempt import AttemptRepo
from app.repositories.cache import StatsCache
from app.schemas.attempt import AttemptCreate, AttemptQuery
from app.services.card import ensure_active

log = structlog.get_logger()


def same_request(done: Attempt | None, data: AttemptCreate) -> Attempt:
    if done is None or any(getattr(done, f) != v for f, v in data.model_dump().items()):
        raise KeyReused("цей Idempotency-Key уже застосовано до іншої відповіді")
    return done


class AttemptService:
    def __init__(self, repo: AttemptRepo, cache: StatsCache) -> None:
        self.repo = repo
        self.cache = cache

    async def create(
        self, user_id: int, deck: Deck, data: AttemptCreate, key: str | None
    ) -> Attempt:
        # повтор із тим самим ключем повертає першу спробу, а не створює другу
        if key and (done := await self.repo.by_key(user_id, key)):
            return same_request(done, data)
        ensure_active(deck)
        attempt = await self.repo.add(user_id, key, data.model_dump())
        await self.cache.drop(user_id)  # нова відповідь змінює статистику — знецінення тут
        if attempt is not None:
            log.info(
                "attempt_recorded",
                attempt_id=attempt.id,
                card_id=attempt.card_id,
                correct=attempt.correct,
                response_ms=attempt.response_ms,
            )
        # None: паралельний повтор із тим самим ключем записав спробу першим
        return attempt or same_request(await self.repo.by_key(user_id, key or ""), data)

    async def get(self, attempt_id: int, user_id: int | None) -> Attempt | None:
        return await self.repo.get(attempt_id, user_id)

    async def page(self, user_id: int | None, query: AttemptQuery) -> tuple[list[Attempt], int]:
        return await self.repo.page(user_id, query)

    async def stats(self, user_id: int) -> list[dict[str, Any]]:
        if (cached := await self.cache.get(user_id)) is not None:
            return cached
        rows = await self.repo.stats(user_id)
        await self.cache.put(user_id, rows)
        return rows
