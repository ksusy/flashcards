from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.core import db
from app.main import app
from tests.conftest import ANN


@pytest.fixture
async def real_client(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    # справжня get_session (без підміни), лише фабрика дивиться в тестову базу: COMMIT іде на диск
    monkeypatch.setattr(db, "SessionFactory", async_sessionmaker(engine, expire_on_commit=False))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


async def test_created_deck_is_committed_before_response(
    real_client: AsyncClient, engine: AsyncEngine
) -> None:
    r = await real_client.post("/api/v2/decks", json={"title": "Commit"}, headers=ANN)
    assert r.status_code == 201
    try:
        # інше з'єднання бачить лише закомічене: тіло відповіді формується з пам'яті
        async with engine.connect() as other:
            found = await other.scalar(
                text("select count(*) from decks where id = :i"), {"i": r.json()["id"]}
            )
        assert found == 1
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("delete from decks where title = 'Commit'"))
