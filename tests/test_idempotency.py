from httpx import AsyncClient

from tests.conftest import ANN


async def make_card(client: AsyncClient) -> int:
    deck = (await client.post("/api/v1/decks", json={"title": "EN"}, headers=ANN)).json()
    card = await client.post(
        f"/api/v1/decks/{deck['id']}/cards", json={"front": "run", "back": "бігти"}, headers=ANN
    )
    return int(card.json()["id"])


async def test_delete_is_idempotent(client: AsyncClient) -> None:
    deck = (await client.post("/api/v1/decks", json={"title": "EN"}, headers=ANN)).json()
    first = await client.delete(f"/api/v1/decks/{deck['id']}", headers=ANN)
    second = await client.delete(f"/api/v1/decks/{deck['id']}", headers=ANN)
    assert (first.status_code, second.status_code) == (204, 204)
    assert second.content == b""
    assert (await client.get(f"/api/v1/decks/{deck['id']}", headers=ANN)).status_code == 404


async def test_repeat_post_keeps_one_row(client: AsyncClient) -> None:
    body = {"card_id": await make_card(client), "correct": True, "response_ms": 1500}
    h = {**ANN, "Idempotency-Key": "k-1"}
    a = await client.post("/api/v1/attempts", json=body, headers=h)
    b = await client.post("/api/v1/attempts", json=body, headers=h)
    assert a.status_code == b.status_code == 201
    assert a.json() == b.json()
    page = await client.get("/api/v1/attempts", headers=ANN)
    assert page.json()["total"] == 1


async def test_post_without_key_creates_two(client: AsyncClient) -> None:
    body = {"card_id": await make_card(client), "correct": False, "response_ms": 900}
    for _ in range(2):
        await client.post("/api/v1/attempts", json=body, headers=ANN)
    assert (await client.get("/api/v1/attempts", headers=ANN)).json()["total"] == 2


async def test_same_key_other_body_is_409(client: AsyncClient) -> None:
    body = {"card_id": await make_card(client), "correct": True, "response_ms": 1500}
    h = {**ANN, "Idempotency-Key": "k-2"}
    await client.post("/api/v1/attempts", json=body, headers=h)
    r = await client.post("/api/v1/attempts", json={**body, "correct": False}, headers=h)
    assert r.status_code == 409
