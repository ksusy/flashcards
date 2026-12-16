import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.models import Attempt, Card, Deck
from app.repositories.attempt import AttemptRepo
from app.repositories.cache import StatsCache
from app.repositories.card import CardRepo
from app.schemas.attempt import AttemptCreate
from app.schemas.card import CardCreate
from app.services.attempt import AttemptService
from app.services.card import CardService
from tests.conftest import IDS, TEST_URL

# справжні COMMIT поза транзакцією тесту: потрібна лише готова схема й користувачі
pytestmark = pytest.mark.usefixtures("schema")


async def add_card(engine: AsyncEngine, deck_id: int, front: str) -> Card:
    # окрема сесія й транзакція, як у двох паралельних запитах
    async with AsyncSession(engine, expire_on_commit=False) as s, s.begin():
        deck = await s.get_one(Deck, deck_id)
        return await CardService(CardRepo(s), StatsCache()).create(
            deck, CardCreate(front=front, back="a")
        )


async def test_last_slot_goes_to_one_of_two() -> None:
    # справжні COMMIT, тому без транзакції тесту; колоду прибираємо в finally
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        deck_id = await conn.scalar(
            text(
                "insert into decks (owner_id, title, daily_goal, new_per_day, card_slots)"
                " values (:owner, 'race', 20, 10, 1) returning id"
            ),
            {"owner": IDS["ann@example.com"]},
        )
    try:
        both = [add_card(engine, deck_id, f"q{i}") for i in (1, 2)]
        results = await asyncio.gather(*both, return_exceptions=True)
        assert sorted(type(r).__name__ for r in results) == ["Card", "NoCardSlots"]
        async with engine.connect() as conn:
            slots = await conn.scalar(
                text("select card_slots from decks where id = :id"), {"id": deck_id}
            )
            cards = await conn.scalar(
                text("select count(*) from cards where deck_id = :id"), {"id": deck_id}
            )
        assert (slots, cards) == (0, 1)
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("delete from decks where id = :id"), {"id": deck_id})
        await engine.dispose()


async def answer(engine: AsyncEngine, deck_id: int, card_id: int) -> Attempt:
    async with AsyncSession(engine, expire_on_commit=False) as s, s.begin():
        deck = await s.get_one(Deck, deck_id)
        data = AttemptCreate(card_id=card_id, correct=True, response_ms=900)
        return await AttemptService(AttemptRepo(s), StatsCache()).create(
            IDS["ann@example.com"], deck, data, "retry-1"
        )


async def test_parallel_retry_with_same_key_gets_first_attempt() -> None:
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        deck_id = await conn.scalar(
            text(
                "insert into decks (owner_id, title, daily_goal, new_per_day)"
                " values (:owner, 'retry', 20, 10) returning id"
            ),
            {"owner": IDS["ann@example.com"]},
        )
        card_id = await conn.scalar(
            text("insert into cards (deck_id, front, back) values (:d, 'q', 'a') returning id"),
            {"d": deck_id},
        )
    try:
        # клієнт перепослав відповідь, поки перший запит ще не закомічений
        first, second = await asyncio.gather(*(answer(engine, deck_id, card_id) for _ in (1, 2)))
        assert first.id == second.id
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("delete from decks where id = :id"), {"id": deck_id})
        await engine.dispose()
