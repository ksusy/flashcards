from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.common import flush


class UserRepo:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, email: str, pw_hash: str) -> User:
        user = User(email=email, pw_hash=pw_hash)
        self.session.add(user)
        await flush(self.session)  # дубль пошти падає тут унікальним індексом, без вікна
        await self.session.refresh(user)  # роль і is_active ставить база
        return user

    async def by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def is_active(self, user_id: int) -> bool:
        stmt = select(User.is_active).where(User.id == user_id)
        return bool(await self.session.scalar(stmt))
