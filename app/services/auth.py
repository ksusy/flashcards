import uuid
from datetime import UTC, datetime

from app.core.security import (
    ACCESS_TTL,
    DUMMY_HASH,
    REFRESH_TTL,
    access_token,
    check_password,
    digest,
    hash_password,
    refresh_token,
)
from app.models import User
from app.repositories.token import TokenRepo
from app.repositories.user import UserRepo
from app.schemas.auth import TokenPair


class AuthService:
    def __init__(self, users: UserRepo, tokens: TokenRepo) -> None:
        self.users = users
        self.tokens = tokens

    async def register(self, email: str, password: str) -> User:
        return await self.users.add(email, await hash_password(password))

    async def login(self, email: str, password: str) -> TokenPair | None:
        user = await self.users.by_email(email)
        # пошти немає — однаково перевіряємо пароль, проти пустушки: час не видає, чи є акаунт
        ok = await check_password(user.pw_hash if user else DUMMY_HASH, password)
        if user is None or not ok or not user.is_active:
            return None
        return await self.issue(user.id, uuid.uuid4())

    async def issue(self, user_id: int, family_id: uuid.UUID) -> TokenPair:
        refresh = refresh_token(user_id)
        expires = datetime.now(UTC) + REFRESH_TTL
        await self.tokens.add(digest(refresh), family_id, user_id, expires)
        ttl = int(ACCESS_TTL.total_seconds())
        return TokenPair(access_token=access_token(user_id), refresh_token=refresh, expires_in=ttl)
