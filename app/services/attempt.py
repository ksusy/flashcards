from app.models import Attempt, Deck
from app.repositories.attempt import AttemptRepo
from app.schemas.attempt import AttemptCreate, AttemptQuery
from app.services.card import ensure_active
from app.services.errors import Conflict


class AttemptService:
    def __init__(self, repo: AttemptRepo) -> None:
        self.repo = repo

    async def create(
        self, user_id: int, deck: Deck, data: AttemptCreate, key: str | None
    ) -> Attempt:
        # повтор із тим самим ключем повертає першу спробу, а не створює другу
        if key and (done := await self.repo.by_key(user_id, key)):
            if any(getattr(done, f) != v for f, v in data.model_dump().items()):
                raise Conflict("Idempotency-Key уже використано для іншого запиту")
            return done
        ensure_active(deck)
        return await self.repo.add(user_id, key, data.model_dump())

    async def get(self, attempt_id: int, user_id: int) -> Attempt | None:
        return await self.repo.get(attempt_id, user_id)

    async def page(self, user_id: int, query: AttemptQuery) -> tuple[list[Attempt], int]:
        return await self.repo.page(user_id, query)
