from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient

from app.clients.dictionary import get_dictionary
from app.main import app
from app.models import Card, Deck
from tests.conftest import ANN, BOB, MOD

ACTORS = {"анонім": {}, "власник": ANN, "сторонній": BOB, "працівник": MOD}
NEW = {"title": "змінено"}
# (метод, шлях, тіло, коди власника, стороннього й працівника); аноніму завжди 401.
# Працівник (moderator) читає чуже, але не змінює; DELETE чужого — 204 без видалення (контракт ЛР3)
ROUTES: list[tuple[str, str, dict[str, Any] | None, int, int, int]] = [
    ("GET", "/api/v1/decks/{deck}", None, 200, 404, 200),
    ("GET", "/api/v2/decks/{deck}", None, 200, 404, 200),
    ("PATCH", "/api/v1/decks/{deck}", NEW, 200, 404, 404),
    ("PATCH", "/api/v2/decks/{deck}", NEW, 200, 404, 404),
    ("DELETE", "/api/v1/decks/{deck}", None, 204, 204, 204),
    ("DELETE", "/api/v2/decks/{deck}", None, 204, 204, 204),
    ("GET", "/api/v1/decks/{deck}/cards", None, 200, 404, 200),
    ("POST", "/api/v1/decks/{deck}/cards", {"front": "нове", "back": "x"}, 201, 404, 404),
    ("GET", "/api/v1/cards/{card}", None, 200, 404, 200),
    ("PATCH", "/api/v1/cards/{card}", {"back": "змінено"}, 200, 404, 404),
    ("DELETE", "/api/v1/cards/{card}", None, 204, 204, 204),
    ("GET", "/api/v1/cards/{card}/definition", None, 200, 404, 200),
    ("GET", "/api/v1/attempts/{attempt}", None, 200, 404, 200),
    ("DELETE", "/api/v1/admin/decks/{deck}", None, 403, 403, 403),
    ("DELETE", "/api/v1/admin/cards/{card}", None, 403, 403, 403),
]
# де лежить об'єкт, який DELETE не мав зачепити
CANONICAL = {"{deck}": "/api/v1/decks/{deck}", "{card}": "/api/v1/cards/{card}"}


class Found:
    async def define(self, word: str) -> str | None:
        return f"значення {word}"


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
    ("method", "url", "body", "owner", "stranger", "staff"),
    ROUTES,
    ids=lambda v: v if isinstance(v, str) else None,
)
async def test_access(
    client: AsyncClient,
    ann_ids: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
    actor: str,
    method: str,
    url: str,
    body: dict[str, Any] | None,
    owner: int,
    stranger: int,
    staff: int,
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_dictionary, Found)  # без мережі
    expected = {"анонім": 401, "власник": owner, "сторонній": stranger, "працівник": staff}[actor]
    r = await client.request(method, url.format(**ann_ids), json=body, headers=ACTORS[actor])
    assert r.status_code == expected, f"{actor} {method} {url}: {r.status_code}"
    if method == "DELETE" and actor != "власник":
        target = next(v for k, v in CANONICAL.items() if k in url)
        assert (await client.get(target.format(**ann_ids), headers=ANN)).status_code == 200
