import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.core.config import settings

ACCESS_TTL = timedelta(minutes=15)  # найгірший випадок: стільки живе доступ заблокованого акаунта
REFRESH_TTL = timedelta(days=30)
ALGORITHM = "HS256"

hasher = PasswordHasher(
    time_cost=settings.argon2_time_cost, memory_cost=settings.argon2_memory_cost, parallelism=1
)

# пустушка для входу з неіснуючою поштою: перевірка коштує стільки ж, скільки справжня
DUMMY_HASH = hasher.hash(secrets.token_hex(16))


async def hash_password(password: str) -> str:
    # ~0.1 с CPU: у потоці, щоб не зупиняти цикл подій (урок ЛР1)
    return await asyncio.to_thread(hasher.hash, password)


async def check_password(pw_hash: str, password: str) -> bool:
    try:
        return await asyncio.to_thread(hasher.verify, pw_hash, password)
    except VerificationError:
        return False


def _encode(user_id: int, typ: str, ttl: timedelta, **extra: Any) -> str:
    claims = {"sub": str(user_id), "exp": datetime.now(UTC) + ttl, "typ": typ, **extra}
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def access_token(user_id: int) -> str:
    return _encode(user_id, "access", ACCESS_TTL)


def refresh_token(user_id: int) -> str:
    # jti: два токени, видані в ту саму секунду, мають різні хеші в базі
    return _encode(user_id, "refresh", REFRESH_TTL, jti=secrets.token_hex(16))


def access_user_id(token: str) -> int | None:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],  # білий список: токен не обирає алгоритм сам
            options={"require": ["sub", "exp", "typ"]},  # без exp токен був би вічним
        )
    except jwt.PyJWTError:
        return None
    # refresh підписаний тим самим ключем: без перевірки типу він відкрив би API на 30 днів
    return int(claims["sub"]) if claims["typ"] == "access" else None


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
