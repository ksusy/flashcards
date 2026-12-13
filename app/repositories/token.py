import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken
from app.repositories.common import flush


class TokenRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(
        self, token_hash: str, family_id: uuid.UUID, user_id: int, expires: datetime
    ) -> None:
        row = RefreshToken(
            token_hash=token_hash, family_id=family_id, user_id=user_id, expires_at=expires
        )
        self.session.add(row)
        await flush(self.session)

    async def claim(self, token_hash: str) -> tuple[int, uuid.UUID] | None:
        # перевірка й позначка в одному UPDATE: два паралельні обміни не отримають дві пари
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.used_at.is_(None),
                RefreshToken.revoked.is_(False),
                RefreshToken.expires_at > func.now(),
            )
            .values(used_at=func.now())
            .returning(RefreshToken.user_id, RefreshToken.family_id)
        )
        row = (await self.session.execute(stmt)).one_or_none()
        return (row.user_id, row.family_id) if row else None

    async def get(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return await self.session.scalar(stmt)

    async def revoke_family(self, family_id: uuid.UUID) -> None:
        stmt = update(RefreshToken).where(RefreshToken.family_id == family_id)
        await self.session.execute(stmt.values(revoked=True))
