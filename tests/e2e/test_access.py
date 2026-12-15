from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient

from app.models import Card, Deck
from tests.conftest import ANN, BOB, MOD

ACTORS = {"анонім": {}, "власник": ANN, "сторонній": BOB, "працівник": MOD}
# (метод, шлях, тіло, код працівника): працівник читає чуже, але змінювати не може
ROUTES: list[tuple[str, str, dict[str, Any] | None, int]] = [
    ("GET", "/api/v1/decks/{deck}", None, 200),
    ("GET", "/api/v2/decks/{deck}", None, 200),
    ("GET", "/api/v1/decks/{deck}/cards", None, 200),
    ("PATCH", "/api/v2/decks/{deck}", {"title": "змінено"}, 404),
    ("GET", "/api/v1/cards/{card}", None, 200),
    ("PATCH", "/api/v1/cards/{card}", {"back": "змінено"}, 404),
    ("GET", "/api/v1/attempts/{attempt}", None, 200),
]


@pytest.fixture
async def ann_ids(
    client: AsyncClient,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
) -> dict[str, int]:
    deck = await make_deck()
    card = await make_card(deck)
    answer = {"card_id": card.id, "correct": True, "response_ms": 900}
    attempt = (await client.post("/api/v1/attempts", json=answer, headers=ANN)).json()
    return {"deck": deck.id, "card": card.id, "attempt": attempt["id"]}


@pytest.mark.parametrize("actor", ACTORS)
@pytest.mark.parametrize(
    ("method", "url", "body", "staff_code"), ROUTES, ids=lambda v: v if isinstance(v, str) else None
)
async def test_access(
    client: AsyncClient,
    ann_ids: dict[str, int],
    actor: str,
    method: str,
    url: str,
    body: dict[str, Any] | None,
    staff_code: int,
) -> None:
    expected = {"анонім": 401, "власник": 200, "сторонній": 404, "працівник": staff_code}[actor]
    r = await client.request(method, url.format(**ann_ids), json=body, headers=ACTORS[actor])
    assert r.status_code == expected, f"{actor} {method} {url}: {r.status_code}"
