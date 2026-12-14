import os

# до імпорту застосунку: свій секрет (захардкоджений у коді ключ тут не спрацює) і дешевий Argon2
os.environ["JWT_SECRET"] = "test-only-secret-" + "x" * 32
os.environ["ARGON2_MEMORY_COST"] = "8192"
os.environ["ARGON2_TIME_COST"] = "1"
os.environ["LAB1_ROUTES"] = "true"  # тести ЛР1 ходять у вимірювальні маршрути

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.db import get_session
from app.core.security import access_token, hash_password
from app.main import app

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

# тестова база поруч із робочою в тому самому контейнері
TEST_URL = make_url(settings.database_url).set(database="flashcards_test")


async def create_test_db() -> None:
    engine = create_async_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        found = await conn.scalar(
            text("select 1 from pg_database where datname = :n"), {"n": TEST_URL.database}
        )
        if not found:
            await conn.execute(text(f'create database "{TEST_URL.database}"'))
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


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    # схема тим самим ланцюгом міграцій, що й у бою, а не create_all()
    asyncio.run(create_test_db())
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_URL.render_as_string(hide_password=False))
    command.upgrade(cfg, "head")
    asyncio.run(seed_users())


@pytest.fixture
def statements() -> list[str]:
    return []


@pytest.fixture
async def session(statements: list[str]) -> AsyncIterator[AsyncSession]:
    # тест — одна зовнішня транзакція з відкотом: база після тесту та сама
    engine = create_async_engine(TEST_URL, poolclass=NullPool)

    def count(*args: Any) -> None:
        statements.append(args[2])  # текст SQL: лічильник запитів для тесту на N+1

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    async with engine.connect() as conn:
        await conn.begin()
        async with AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as s:
            yield s
        await conn.rollback()
    await engine.dispose()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def test_session() -> AsyncIterator[AsyncSession]:
        # межа транзакції запиту стає SAVEPOINT усередині транзакції тесту
        async with session.begin():
            yield session

    app.dependency_overrides[get_session] = test_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
