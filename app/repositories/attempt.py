from typing import Any

from sqlalchemy import Float, Integer, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attempt, Card, Deck
from app.repositories.common import owner_is
from app.schemas.attempt import AttemptQuery, decode_cursor


class AttemptRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, user_id: int, key: str | None, data: dict[str, Any]) -> Attempt | None:
        # паралельний повтор з тим самим ключем чекає на індексі, а потім нічого не вставляє: None
        stmt = (
            insert(Attempt)
            .values(user_id=user_id, idempotency_key=key, **data)
            .on_conflict_do_nothing(constraint="uq_attempts_user_key")
            .returning(Attempt)
        )
        return await self.session.scalar(stmt)

    async def by_key(self, user_id: int, key: str) -> Attempt | None:
        stmt = select(Attempt).where(Attempt.user_id == user_id, Attempt.idempotency_key == key)
        return await self.session.scalar(stmt)

    async def get(self, attempt_id: int, user_id: int | None) -> Attempt | None:
        stmt = select(Attempt).where(Attempt.id == attempt_id, *owner_is(Attempt.user_id, user_id))
        return await self.session.scalar(stmt)

    async def page(self, user_id: int | None, p: AttemptQuery) -> tuple[list[Attempt], int]:
        stmt = select(Attempt).where(*owner_is(Attempt.user_id, user_id))
        if p.card_id is not None:
            stmt = stmt.where(Attempt.card_id == p.card_id)
        if p.correct is not None:
            stmt = stmt.where(Attempt.correct == p.correct)
        total = await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
        if p.cursor:
            # кортеж (answered_at, id): id робить ключ унікальним, однаковий час не губить рядки
            stmt = stmt.where(tuple_(Attempt.answered_at, Attempt.id) < decode_cursor(p.cursor))
        # той самий порядок і напрямок, що в умові курсора й індексі (user_id, answered_at, id)
        newest = stmt.order_by(Attempt.answered_at.desc(), Attempt.id.desc())
        items = await self.session.scalars(newest.limit(p.limit).offset(p.offset))
        return list(items), total or 0

    async def stats(self, user_id: int) -> list[dict[str, Any]]:
        # агрегат по всьому журналу користувача: десятки тисяч рядків — кандидат на кеш
        stmt = (
            select(
                Deck.id.label("deck_id"),
                Deck.title,
                func.count(Attempt.id).label("answers"),
                func.avg(Attempt.correct.cast(Integer)).cast(Float).label("accuracy"),
                func.avg(Attempt.response_ms).cast(Float).label("avg_response_ms"),
            )
            .join(Card, Card.id == Attempt.card_id)
            .join(Deck, Deck.id == Card.deck_id)
            .where(Attempt.user_id == user_id)
            .group_by(Deck.id)
            .order_by(Deck.id)
        )
        return [dict(row._mapping) for row in await self.session.execute(stmt)]
