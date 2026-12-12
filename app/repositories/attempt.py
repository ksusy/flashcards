from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attempt
from app.schemas.attempt import AttemptQuery


class AttemptRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, user_id: int, key: str | None, data: dict[str, Any]) -> Attempt:
        attempt = Attempt(user_id=user_id, idempotency_key=key, **data)
        self.session.add(attempt)
        await self.session.flush()
        return attempt

    async def by_key(self, user_id: int, key: str) -> Attempt | None:
        stmt = select(Attempt).where(Attempt.user_id == user_id, Attempt.idempotency_key == key)
        return await self.session.scalar(stmt)

    async def get(self, attempt_id: int, user_id: int) -> Attempt | None:
        stmt = select(Attempt).where(Attempt.id == attempt_id, Attempt.user_id == user_id)
        return await self.session.scalar(stmt)

    async def page(self, user_id: int, p: AttemptQuery) -> tuple[list[Attempt], int]:
        stmt = select(Attempt).where(Attempt.user_id == user_id)
        if p.card_id is not None:
            stmt = stmt.where(Attempt.card_id == p.card_id)
        if p.correct is not None:
            stmt = stmt.where(Attempt.correct == p.correct)
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        newest = stmt.order_by(Attempt.answered_at.desc(), Attempt.id.desc())
        items = await self.session.scalars(newest.limit(p.limit).offset(p.offset))
        return list(items), total or 0
