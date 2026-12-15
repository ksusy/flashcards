from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ANN, BOB

COUNT = text("select count(*) from decks")


# кожен тест бачить порожню таблицю й id з 1 — незалежно від порядку й від сусіда
async def test_first_deck_is_alone(client: AsyncClient, session: AsyncSession) -> None:
    r = await client.post("/api/v2/decks", json={"title": "Перша"}, headers=ANN)
    assert r.json()["id"] == 1
    async with session.begin():
        assert await session.scalar(COUNT) == 1


async def test_second_deck_is_alone_too(client: AsyncClient, session: AsyncSession) -> None:
    r = await client.post("/api/v2/decks", json={"title": "Друга"}, headers=BOB)
    assert r.json()["id"] == 1
    async with session.begin():
        assert await session.scalar(COUNT) == 1
