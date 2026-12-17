from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.main import app
from tests.conftest import ANN, BOB

V1, V2 = "/api/v1/decks", "/api/v2/decks"


async def test_v1_announces_sunset(client: AsyncClient) -> None:
    r = await client.get(V1, headers=ANN)
    assert r.status_code == 200
    assert r.headers["deprecation"] == "true"
    assert r.headers["sunset"] == "Wed, 30 Jun 2027 23:59:59 GMT"  # HTTP-дата, RFC 8594
    assert r.headers["link"] == '</api/v2/decks>; rel="successor-version"'


async def test_v2_shape_and_shared_service(client: AsyncClient) -> None:
    body = {"title": "V2", "limits": {"daily_goal": 30, "new_per_day": 5}}
    created = await client.post(V2, json=body, headers=ANN)
    assert created.status_code == 201 and created.headers["location"].startswith("/api/v2/")
    deck = created.json()
    assert deck["limits"] == {"daily_goal": 30, "new_per_day": 5}
    assert "daily_goal" not in deck and "archived" not in deck
    # той самий рядок через v1 — плоска форма: обидві версії читають один сервіс
    old = (await client.get(f"{V1}/{deck['id']}", headers=ANN)).json()
    assert (old["daily_goal"], old["new_per_day"]) == (30, 5)
    patched = await client.patch(
        f"{V2}/{deck['id']}", json={"limits": {"new_per_day": 40}}, headers=ANN
    )
    assert patched.status_code == 409 and patched.json()["type"].endswith("/goal-exceeded")


async def test_after_sunset_v1_is_410_and_v2_works(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "v1_decks_sunset", datetime(2020, 1, 1, tzinfo=UTC))
    r = await client.get(f"{V1}/5", headers=ANN)
    assert r.status_code == 410 and r.headers["content-type"] == "application/problem+json"
    assert r.json()["successor"] == "/api/v2/decks/5"
    assert r.json()["docs"].endswith("/docs/api-contract.md#версія-2-колод-лр6")
    assert (await client.get(V2, headers=ANN)).status_code == 200


def test_v1_decks_marked_deprecated_in_openapi() -> None:
    paths = app.openapi()["paths"]
    assert paths["/api/v1/decks/{deck_id}"]["get"]["deprecated"] is True
    assert "deprecated" not in paths["/api/v2/decks/{deck_id}"]["get"]
    assert "deprecated" not in paths["/api/v1/cards/{card_id}"]["get"]


async def test_v2_delete_of_foreign_deck_is_404(client: AsyncClient) -> None:
    deck = (await client.post("/api/v2/decks", json={"title": "Ann"}, headers=ANN)).json()
    assert (await client.delete(f"/api/v2/decks/{deck['id']}", headers=BOB)).status_code == 404
    assert (await client.get(f"/api/v2/decks/{deck['id']}", headers=ANN)).status_code == 200
