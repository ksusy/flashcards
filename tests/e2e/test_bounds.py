from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient

from app.models import Card, Deck
from tests.conftest import ANN

# по два сусідні значення з кожного краю: пара ловить переплутаний знак нерівності на своєму краї
EDGES = ["нижче", "мінімум", "максимум", "вище"]


def edges(low: Any, min_: Any, max_: Any, high: Any) -> list[Any]:
    return [
        pytest.param(v, c, id=i)
        for v, c, i in zip((low, min_, max_, high), (422, 201, 201, 422), EDGES, strict=True)
    ]


@pytest.mark.parametrize(("value", "code"), edges(0, 1, 500, 501))
async def test_daily_goal_bounds(client: AsyncClient, value: int, code: int) -> None:
    body = {"title": "Ціль", "daily_goal": value, "new_per_day": 0}
    assert (await client.post("/api/v1/decks", json=body, headers=ANN)).status_code == code


@pytest.mark.parametrize(("value", "code"), edges(-1, 0, 100, 101))
async def test_new_per_day_bounds(client: AsyncClient, value: int, code: int) -> None:
    body = {"title": "Нові", "daily_goal": 500, "new_per_day": value}
    assert (await client.post("/api/v1/decks", json=body, headers=ANN)).status_code == code


@pytest.mark.parametrize(("value", "code"), edges("", "a", "a" * 100, "a" * 101))
async def test_title_length_bounds(client: AsyncClient, value: str, code: int) -> None:
    assert (
        await client.post("/api/v1/decks", json={"title": value}, headers=ANN)
    ).status_code == code


@pytest.mark.parametrize(
    ("new", "code"), [(20, 201), (21, 422)], ids=["дорівнює цілі", "більше за ціль"]
)
async def test_new_per_day_up_to_goal(client: AsyncClient, new: int, code: int) -> None:
    # бізнес-межа new_per_day <= daily_goal: рівність дозволена
    body = {"title": "Правило", "daily_goal": 20, "new_per_day": new}
    assert (await client.post("/api/v1/decks", json=body, headers=ANN)).status_code == code


@pytest.mark.parametrize(("value", "code"), edges("", "q", "q" * 300, "q" * 301))
async def test_card_front_bounds(
    client: AsyncClient, make_deck: Callable[..., Awaitable[Deck]], value: str, code: int
) -> None:
    deck = await make_deck()
    body = {"front": value, "back": "a"}
    assert (
        await client.post(f"/api/v1/decks/{deck.id}/cards", json=body, headers=ANN)
    ).status_code == code


@pytest.mark.parametrize(("value", "code"), edges(-1, 0, 600_000, 600_001))
async def test_response_ms_bounds(
    client: AsyncClient,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
    value: int,
    code: int,
) -> None:
    card = await make_card(await make_deck())
    body = {"card_id": card.id, "correct": True, "response_ms": value}
    assert (await client.post("/api/v1/attempts", json=body, headers=ANN)).status_code == code


@pytest.mark.parametrize(("value", "code"), edges("p" * 7, "p" * 8, "p" * 128, "p" * 129))
async def test_password_length_bounds(client: AsyncClient, value: str, code: int) -> None:
    body = {"email": "bounds@example.com", "password": value}
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == code
    if code == 422:
        assert {"type", "title", "status", "detail", "errors"} <= set(r.json())  # формат ЛР6
