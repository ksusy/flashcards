from collections.abc import Awaitable, Callable

from httpx import AsyncClient

from app.models import Card, Deck
from app.repositories.cache import redis, stats_key
from tests.conftest import ANN, BOB, IDS

STATS = "/api/v1/stats"


async def test_stats_cached_then_invalidated_by_new_answer(
    client: AsyncClient,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
) -> None:
    card = await make_card(await make_deck())
    answer = {"card_id": card.id, "correct": True, "response_ms": 100}
    await client.post("/api/v1/attempts", json=answer, headers=ANN)
    first = await client.get(STATS, headers=ANN)
    cached = await client.get(STATS, headers=ANN)
    assert first.json()[0]["answers"] == cached.json()[0]["answers"] == 1
    # з кешу: лише запит користувача з токена, агрегату в базі немає
    assert int(cached.headers["x-sql-count"]) < int(first.headers["x-sql-count"])
    assert cached.headers["x-elapsed-ms"] == cached.headers["x-process-time"]
    ttl = await redis.ttl(stats_key(IDS["ann@example.com"]))
    assert 60 <= ttl <= 70  # TTL з розкидом, а не -1 (вічний ключ)
    await client.post("/api/v1/attempts", json={**answer, "correct": False}, headers=ANN)
    fresh = (await client.get(STATS, headers=ANN)).json()[0]
    assert (fresh["answers"], fresh["accuracy"]) == (2, 0.5)  # знецінено записом, а не TTL


async def test_stats_are_personal(
    client: AsyncClient,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
) -> None:
    card = await make_card(await make_deck())
    await client.post(
        "/api/v1/attempts",
        json={"card_id": card.id, "correct": True, "response_ms": 1},
        headers=ANN,
    )
    assert len((await client.get(STATS, headers=ANN)).json()) == 1

    assert (
        await client.get(STATS, headers=BOB)
    ).json() == []  # ключ без user_id віддав би дані ann


async def test_stats_invalidated_by_deck_rename(
    client: AsyncClient,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
) -> None:
    deck = await make_deck()
    card = await make_card(deck)
    answer = {"card_id": card.id, "correct": True, "response_ms": 100}
    await client.post("/api/v1/attempts", json=answer, headers=ANN)
    await client.get(STATS, headers=ANN)  # кладе статистику в кеш
    await client.patch(f"/api/v1/decks/{deck.id}", json={"title": "Нова назва"}, headers=ANN)
    assert (await client.get(STATS, headers=ANN)).json()[0]["title"] == "Нова назва"
