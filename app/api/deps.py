from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import Depends, Path
from fastapi.security import OAuth2PasswordBearer

from app.core.db import Session
from app.core.errors import Forbidden, NotFound, Unauthorized
from app.core.security import access_user_id
from app.errors import PROBLEM_CONTENT
from app.models import Role, User
from app.repositories.attempt import AttemptRepo
from app.repositories.cache import StatsCache
from app.repositories.card import CardRepo
from app.repositories.deck import DeckRepo
from app.repositories.job import JobRepo
from app.repositories.token import TokenRepo
from app.repositories.user import UserRepo
from app.schemas.common import MAX_ID
from app.services.attempt import AttemptService
from app.services.auth import AuthService
from app.services.card import CardService
from app.services.deck import DeckService
from app.services.jobs import JobService

# id у шляху в межах PostgreSQL integer: інакше 500 від драйвера
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]


# усі сервіси запиту працюють в одній сесії, отже в одній транзакції
async def get_decks(session: Session) -> DeckService:
    return DeckService(DeckRepo(session), StatsCache())


async def get_cards(session: Session) -> CardService:
    return CardService(CardRepo(session), StatsCache())


async def get_jobs(session: Session) -> JobService:
    return JobService(JobRepo(session))


async def get_attempts(session: Session) -> AttemptService:
    return AttemptService(AttemptRepo(session), StatsCache())


async def get_auth(session: Session) -> AuthService:
    return AuthService(UserRepo(session), TokenRepo(session))


# ланка 1: токен із заголовка Authorization; tokenUrl дає кнопку Authorize у /docs
bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


async def current_user(session: Session, token: Annotated[str, Depends(bearer)]) -> User:
    # ланка 2: «хто ти» — підпис, строк і тип токена, потім акаунт із бази
    user_id = access_user_id(token)
    user = await session.get(User, user_id) if user_id else None
    # звернення до бази робить блокування миттєвим, а не через 15 хвилин
    if user is None or not user.is_active:
        raise Unauthorized("недійсний або прострочений access-токен")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(*roles: Role) -> Callable[[User], Awaitable[User]]:
    # ланка 3: роль дозволяє дію, але нічого не каже про конкретний об'єкт
    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise Forbidden(f"дія потребує ролі {'/'.join(roles)}", required_role=roles[0])
        return user

    return check


async def read_scope(user: CurrentUser) -> int | None:
    # чий об'єкт можна читати: персонал — будь-чий (None), користувач — лише свій
    return None if user.role in (Role.moderator, Role.admin) else user.id


# коди відмов для responses: документ обіцяє рівно те, що кидають маршрути
ERRORS = {
    400: "empty-update: PATCH без жодного поля",
    401: "unauthorized: немає чинного access-токена (Authorization: Bearer)",
    403: "forbidden: роль не дозволяє дію",
    404: "not-found: об'єкта немає або він належить іншому користувачу",
    409: "duplicate, goal-exceeded, deck-archived, no-card-slots або idempotency-key-reused",
    410: "gone: версію вимкнено, поле successor — новий шлях",
    503: "unavailable: зовнішній сервіс не відповів, повторіть через Retry-After",
}


def codes(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {
        status: {"description": ERRORS[status], "content": PROBLEM_CONTENT} for status in statuses
    }


def or_404[T](obj: T | None, what: str) -> T:
    # чужий і відсутній об'єкт відповідають однаково: перебір id нічого не розкриває
    if obj is None:
        raise NotFound(f"{what} не знайдено")
    return obj


def foreign_404(left: object | None, what: str) -> None:
    # після DELETE з умовою власника рядок лишився, отже він чужий (ЛР5: 404); відсутній — 204 (ЛР3)
    if left is not None:
        raise NotFound(f"{what} не знайдено")


Decks = Annotated[DeckService, Depends(get_decks)]
Cards = Annotated[CardService, Depends(get_cards)]
Attempts = Annotated[AttemptService, Depends(get_attempts)]
Auth = Annotated[AuthService, Depends(get_auth)]
Jobs = Annotated[JobService, Depends(get_jobs)]
ReadScope = Annotated[int | None, Depends(read_scope)]
