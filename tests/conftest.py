import os

# до імпорту застосунку: свій секрет (захардкоджений у коді ключ тут не спрацює) і дешевий Argon2
os.environ["JWT_SECRET"] = "test-only-secret-" + "x" * 32
os.environ["ARGON2_MEMORY_COST"] = "8192"
os.environ["ARGON2_TIME_COST"] = "1"
os.environ["LAB1_ROUTES"] = "true"  # тести ЛР1 ходять у вимірювальні маршрути
os.environ["SHUTDOWN_GRACE"] = "0"  # TestClient запускає lifespan: без паузи зупинки
os.environ["METRICS_TOKEN"] = "test-metrics-token"
os.environ["REDIS_URL"] = (
    "redis://localhost:6390/15"  # окрема база Redis: FLUSHDB не чіпає робочий кеш
)

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.db import get_session
from app.core.logs import configure_logging
from app.core.security import access_token, hash_password
from app.main import app
from app.models import Card, Deck
from app.repositories.cache import redis

# заголовки Authorization заповнює фікстура schema: токен містить id, а id видає тестова база
ANN: dict[str, str] = {}
BOB: dict[str, str] = {}
MOD: dict[str, str] = {}
ADMIN: dict[str, str] = {}
IDS: dict[str, int] = {}  # пошта -> id у тестовій базі
PASSWORD = "correct horse battery"
USERS = [
    ("ann@example.com", "user", ANN),
    ("bob@example.com", "user", BOB),
    ("mod@example.com", "moderator", MOD),
    ("admin@example.com", "admin", ADMIN),
]
UPSERT = """insert into users (email, pw_hash, role) values (:email, :pw_hash, :role)
on conflict (email) do update set pw_hash = excluded.pw_hash, role = excluded.role, is_active = true
returning id"""

# тестова база — окрема адреса, НЕ settings.database_url: фікстура з відкатом і міграціями
# на робочій адресі знесла б демонстраційні дані
TEST_URL = make_url(
    os.environ.get(
        "TEST_DATABASE_URL", "postgresql+asyncpg://app:app@localhost:5440/flashcards_test"
    )
)
assert TEST_URL.database and TEST_URL.database.endswith("_test"), "база не тестова"
# послідовності не відкочуються разом із транзакцією: кожен тест починає id з 1
SEQUENCES = ("decks_id_seq", "cards_id_seq", "attempts_id_seq", "refresh_tokens_id_seq")


async def create_db(name: str) -> None:
    engine = create_async_engine(TEST_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        found = await conn.scalar(text("select 1 from pg_database where datname = :n"), {"n": name})
        if not found:
            await conn.execute(text(f'create database "{name}"'))
    await engine.dispose()


async def seed_users() -> None:
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    pw_hash = await hash_password(PASSWORD)
    async with engine.begin() as conn:
        for email, role, headers in USERS:
            params = {"email": email, "pw_hash": pw_hash, "role": role}
            user_id = IDS[email] = await conn.scalar(text(UPSERT), params)
            headers["Authorization"] = f"Bearer {access_token(user_id)}"
    await engine.dispose()


@pytest.fixture(scope="session")
def schema() -> None:
    # схема тим самим ланцюгом міграцій, що й у бою, а не create_all()
    asyncio.run(create_db(str(TEST_URL.database)))
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_URL.render_as_string(hide_password=False))
    command.upgrade(cfg, "head")
    configure_logging("INFO")  # fileConfig з alembic.ini замінив кореневі обробники журналу
    asyncio.run(seed_users())


@pytest.fixture(scope="session")
async def engine(schema: None) -> AsyncIterator[AsyncEngine]:
    # один рушій і пул на весь прогін: з'єднання не відкривається заново в кожному тесті
    engine = create_async_engine(TEST_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
def statements() -> list[str]:
    return []


@pytest.fixture
async def session(engine: AsyncEngine, statements: list[str]) -> AsyncIterator[AsyncSession]:
    # тест — одна зовнішня транзакція з відкатом: до диска нічого не доходить
    async with engine.connect() as conn:
        for seq in SEQUENCES:
            await conn.execute(text(f"select setval('{seq}', 1, false)"))
        await conn.commit()

        def count(*args: Any) -> None:
            statements.append(args[2])  # текст SQL: лічильник запитів для тесту на N+1

        event.listen(conn.sync_connection, "before_cursor_execute", count)
        await conn.begin()
        # create_savepoint: транзакція запиту стає SAVEPOINT, її COMMIT не закриває зовнішню
        async with AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as s:
            yield s
        await conn.rollback()
        event.remove(conn.sync_connection, "before_cursor_execute", count)


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def test_session() -> AsyncIterator[AsyncSession]:
        # межа транзакції запиту стає SAVEPOINT усередині транзакції тесту
        async with session.begin():
            yield session

    # ключ — той самий об'єкт get_session, що його імпортують маршрути (app.core.db)
    app.dependency_overrides[get_session] = test_session
    # кеш не відкочується разом із транзакцією тесту: чистимо, щоб тест не бачив сусіда
    await redis.flushdb()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def make_deck(session: AsyncSession) -> Callable[..., Awaitable[Deck]]:
    # фабрика: тест називає лише поля, що беруть участь у перевірці
    async def make(owner: str = "ann@example.com", **fields: Any) -> Deck:
        values = {"title": "Колода", "daily_goal": 20, "new_per_day": 10, **fields}
        async with session.begin():
            deck = Deck(owner_id=IDS[owner], **values)
            session.add(deck)
        return deck

    return make


@pytest.fixture
def make_card(session: AsyncSession) -> Callable[..., Awaitable[Card]]:
    async def make(deck: Deck, **fields: Any) -> Card:
        values = {"front": f"слово {deck.id}", "back": "переклад", **fields}
        async with session.begin():
            card = Card(deck_id=deck.id, **values)
            session.add(card)
        return card

    return make
