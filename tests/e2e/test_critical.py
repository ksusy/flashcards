from collections.abc import Awaitable, Callable
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Card, Deck
from tests.conftest import ANN

CARD = {"id", "deck_id", "front", "back"}
ATTEMPT = {"id", "card_id", "user_id", "correct", "response_ms", "answered_at"}
MakeDeck = Callable[..., Awaitable[Deck]]
MakeCard = Callable[..., Awaitable[Card]]


async def scalar(session: AsyncSession, sql: str, **params: Any) -> Any:
    # побічний результат питаємо в базі окремим запитом, а не віримо тілу відповіді
    async with session.begin():
        return await session.scalar(text(sql), params)


async def test_add_card_takes_slot_and_is_readable(
    client: AsyncClient, session: AsyncSession, make_deck: MakeDeck
) -> None:
    deck = await make_deck()
    r = await client.post(
        f"/api/v1/decks/{deck.id}/cards", json={"front": "q", "back": "a"}, headers=ANN
    )
    assert r.status_code == 201
    assert set(r.json()) == CARD
    assert r.headers["location"] == f"/api/v1/cards/{r.json()['id']}"
    assert (await client.get(r.headers["location"], headers=ANN)).json() == r.json()
    assert await scalar(session, "select count(*) from cards where deck_id = :d", d=deck.id) == 1
    assert await scalar(session, "select card_slots from decks where id = :d", d=deck.id) == 499


async def test_delete_card_returns_slot_twice_204(
    client: AsyncClient, session: AsyncSession, make_deck: MakeDeck
) -> None:
    deck = await make_deck()
    card = await client.post(
        f"/api/v1/decks/{deck.id}/cards", json={"front": "q", "back": "a"}, headers=ANN
    )
    url = f"/api/v1/cards/{card.json()['id']}"
    first, again = [await client.delete(url, headers=ANN) for _ in range(2)]
    assert (first.status_code, again.status_code) == (204, 204) and first.content == b""
    assert await scalar(session, "select count(*) from cards where deck_id = :d", d=deck.id) == 0
    # місце повернулося один раз, а не двічі
    assert await scalar(session, "select card_slots from decks where id = :d", d=deck.id) == 500


async def test_answer_is_recorded_once(
    client: AsyncClient, session: AsyncSession, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    card_id = (await make_card(await make_deck())).id
    answer = {"card_id": card_id, "correct": True, "response_ms": 2300}
    headers = {**ANN, "Idempotency-Key": "k-critical"}
    first, again = [
        await client.post("/api/v1/attempts", json=answer, headers=headers) for _ in range(2)
    ]
    assert (first.status_code, again.status_code) == (201, 201)
    assert set(first.json()) == ATTEMPT and first.json()["id"] == again.json()["id"]
    assert first.headers["location"] == f"/api/v1/attempts/{first.json()['id']}"
    assert await scalar(session, "select count(*) from attempts where card_id = :c", c=card_id) == 1


async def test_delete_deck_cascades_and_repeats_204(
    client: AsyncClient, session: AsyncSession, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    deck = await make_deck()
    card = await make_card(deck)
    # лише id: відкат SAVEPOINT після 409 чи масовий DELETE протерміновують ORM-об'єкти
    deck_id, card_id = deck.id, card.id
    await client.post(
        "/api/v1/attempts",
        json={"card_id": card_id, "correct": False, "response_ms": 9},
        headers=ANN,
    )
    first, again = [await client.delete(f"/api/v1/decks/{deck_id}", headers=ANN) for _ in range(2)]
    assert (first.status_code, again.status_code) == (204, 204)
    assert (await client.get(f"/api/v1/decks/{deck_id}", headers=ANN)).status_code == 404
    # каскад на боці бази: ні карток, ні спроб без колоди
    assert await scalar(session, "select count(*) from cards where deck_id = :d", d=deck_id) == 0
    assert await scalar(session, "select count(*) from attempts where card_id = :c", c=card_id) == 0


async def test_archive_freezes_deck(
    client: AsyncClient, session: AsyncSession, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    deck = await make_deck()
    card = await make_card(deck)
    # лише id: відкат SAVEPOINT після 409 чи масовий DELETE протерміновують ORM-об'єкти
    deck_id, card_id = deck.id, card.id
    r = await client.patch(f"/api/v1/decks/{deck_id}", json={"archived": True}, headers=ANN)
    assert r.status_code == 200 and r.json()["archived"] is True and r.json()["archived_at"]
    assert r.headers["deprecation"] == "true"  # v1 колод застаріла — заголовок обіцяно в ЛР6
    blocked = await client.post(
        "/api/v1/attempts",
        json={"card_id": card_id, "correct": True, "response_ms": 1},
        headers=ANN,
    )
    assert blocked.status_code == 409 and blocked.json()["type"].endswith("/deck-archived")
    assert await scalar(
        session, "select archived_at is not null from decks where id = :d", d=deck_id
    )
    assert await scalar(session, "select count(*) from attempts where card_id = :c", c=card_id) == 0


async def test_attempt_log_filters(
    client: AsyncClient, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    deck = await make_deck()
    first, second = [(await make_card(deck, front=f)).id for f in ("a", "b")]
    for card_id, correct in ((first, True), (first, False), (second, True)):
        body = {"card_id": card_id, "correct": correct, "response_ms": 5}
        await client.post("/api/v1/attempts", json=body, headers=ANN)
    by_card = (await client.get("/api/v1/attempts", params={"card_id": first}, headers=ANN)).json()
    wrong = (await client.get("/api/v1/attempts", params={"correct": False}, headers=ANN)).json()
    assert by_card["total"] == 2 and {a["card_id"] for a in by_card["items"]} == {first}
    assert wrong["total"] == 1 and wrong["items"][0]["correct"] is False
