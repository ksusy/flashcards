import asyncio
import socket
from collections.abc import AsyncIterator
from contextvars import ContextVar
from typing import Annotated

import httpx
from fastapi import Depends
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# рушій і фабрика — одні на процес; сесія — одна на запит
engine = create_async_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_size=10,
    max_overflow=5,
    pool_pre_ping=True,
    connect_args={"timeout": 3},  # недоступна база — 503 за секунди, а не хвилину очікування
)
# збої з'єднання з базою чи зовнішнім сервісом: інфраструктура, а не код — 503 замість 500;
# решта OSError — баг, 500
DB_DOWN = (
    ConnectionError,
    TimeoutError,
    socket.gaierror,
    OperationalError,
    InterfaceError,
    httpx.RequestError,  # таймаут, обрив зв'язку, нерозбірна відповідь чужого API
    httpx.HTTPStatusError,  # чужий сервіс відповів 5xx
)
# без expire_on_commit=False серіалізація після COMMIT дає MissingGreenlet
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


# лічильник SQL поточного запиту: список, а не число — call_next виконує застосунок в окремій
# задачі, і змінений там int не повернувся б у проміжний обробник; ContextVar — бо запити паралельні
sql_count: ContextVar[list[int] | None] = ContextVar("sql_count", default=None)


@event.listens_for(Engine, "before_cursor_execute")
def count_sql(*_: object) -> None:
    counter = sql_count.get()
    if counter is not None:
        counter[0] += 1


async def get_session() -> AsyncIterator[AsyncSession]:
    # єдина межа транзакції: без винятку — COMMIT, з винятком — ROLLBACK, потім close()
    async with SessionFactory() as session, session.begin():
        yield session


# scope="function": COMMIT до відправлення відповіді, інакше збій коміту клієнт не побачить
Session = Annotated[AsyncSession, Depends(get_session, scope="function")]


async def ping() -> bool:
    try:
        async with asyncio.timeout(1), engine.connect() as conn:
            await conn.execute(text("select 1"))
        return True
    except (OSError, SQLAlchemyError):
        return False
