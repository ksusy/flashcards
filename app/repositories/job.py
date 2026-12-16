import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job
from app.repositories.common import owner_is


class JobRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(
        self, job_id: uuid.UUID, user_id: int, deck_id: int, payload: dict[str, Any]
    ) -> Job | None:
        # гарантія — первинний ключ у базі: паралельний POST з тим самим ключем нічого не вставить
        stmt = (
            insert(Job)
            .values(id=job_id, user_id=user_id, deck_id=deck_id, payload=payload)
            .on_conflict_do_nothing(index_elements=["id"])
            .returning(Job)
        )
        return await self.session.scalar(stmt)

    async def get(self, job_id: uuid.UUID, user_id: int | None) -> Job | None:
        stmt = select(Job).where(Job.id == job_id, *owner_is(Job.user_id, user_id))
        return await self.session.scalar(stmt)

    async def lock(self, job_id: uuid.UUID) -> Job | None:
        # два робітники з тим самим повідомленням не виконують задачу одночасно
        return await self.session.scalar(select(Job).where(Job.id == job_id).with_for_update())
