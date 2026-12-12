from types import SimpleNamespace

from app.repositories.attempt import AttemptRepo
from app.schemas.attempt import AttemptCreate, AttemptQuery
from app.services.card import ensure_active
from app.services.errors import Conflict


class AttemptService:
    def __init__(self, repo: AttemptRepo) -> None:
        self.repo = repo

    def create(
        self, user_id: int, deck: SimpleNamespace, data: AttemptCreate, key: str | None
    ) -> SimpleNamespace:
        # повтор із тим самим ключем повертає першу спробу, а не створює другу
        if key and (done := self.repo.by_key(user_id, key)):
            if any(getattr(done, f) != v for f, v in data.model_dump().items()):
                raise Conflict("Idempotency-Key уже використано для іншого запиту")
            return done
        ensure_active(deck)
        return self.repo.add(user_id, key, data.model_dump())

    def get(self, attempt_id: int, user_id: int) -> SimpleNamespace | None:
        return self.repo.get(attempt_id, user_id)

    def page(self, user_id: int, query: AttemptQuery) -> tuple[list[SimpleNamespace], int]:
        return self.repo.page(user_id, query)
