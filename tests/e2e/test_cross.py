from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ANN, BOB

API = "/api/v1"


async def ann_objects(client: AsyncClient) -> dict[str, int]:
    deck = (await client.post(f"{API}/decks", json={"title": "Ann"}, headers=ANN)).json()
    card = await client.post(
        f"{API}/decks/{deck['id']}/cards", json={"front": "run", "back": "бігти"}, headers=ANN
    )
    answer = {"card_id": card.json()["id"], "correct": True, "response_ms": 900}
    attempt = (await client.post(f"{API}/attempts", json=answer, headers=ANN)).json()
    return {"deck": deck["id"], "card": card.json()["id"], "attempt": attempt["id"]}


# кожен рядок ловить відсутню умову власника в одному маршруті з id у шляху
READS = ["/decks/{deck}", "/decks/{deck}/cards", "/cards/{card}", "/attempts/{attempt}"]
WRITES: list[tuple[str, str, dict[str, Any]]] = [
    ("PATCH", "/decks/{deck}", {"title": "чуже"}),
    ("PATCH", "/cards/{card}", {"back": "чуже"}),
    ("POST", "/decks/{deck}/cards", {"front": "f", "back": "b"}),
    ("POST", "/attempts", {"card_id": "{card}", "correct": False, "response_ms": 1}),
]


@pytest.mark.parametrize("url", READS)
async def test_bob_cannot_read_ann_object(client: AsyncClient, url: str) -> None:
    ids = await ann_objects(client)
    r = await client.get(API + url.format(**ids), headers=BOB)
    assert r.status_code == 404  # той самий код, що й для неіснуючого id


@pytest.mark.parametrize(("method", "url", "body"), WRITES)
async def test_bob_cannot_change_ann_object(
    client: AsyncClient, method: str, url: str, body: dict[str, Any]
) -> None:
    ids = await ann_objects(client)
    filled = {k: int(v.format(**ids)) if v == "{card}" else v for k, v in body.items()}
    r = await client.request(method, API + url.format(**ids), json=filled, headers=BOB)
    assert r.status_code == 404
    deck = (await client.get(f"{API}/decks/{ids['deck']}", headers=ANN)).json()
    assert deck["title"] == "Ann" and deck["card_slots"] == 499  # нічого не змінилось


@pytest.mark.parametrize("url", ["/decks/{deck}", "/cards/{card}"])
async def test_bob_cannot_delete_ann_object(client: AsyncClient, url: str) -> None:
    ids = await ann_objects(client)
    assert (await client.delete(API + url.format(**ids), headers=BOB)).status_code == 404
    # 404 як для читання й зміни, рядок на місці: умова власника стоїть у самому DELETE
    assert (await client.get(API + url.format(**ids), headers=ANN)).status_code == 200


@pytest.mark.parametrize("table", ["decks", "cards", "attempts"])
async def test_collections_are_disjoint_and_complete(
    client: AsyncClient, session: AsyncSession, table: str
) -> None:
    await ann_objects(client)
    deck = (await client.post(f"{API}/decks", json={"title": "Bob"}, headers=BOB)).json()
    card = await client.post(
        f"{API}/decks/{deck['id']}/cards", json={"front": "x", "back": "y"}, headers=BOB
    )
    answer = {"card_id": card.json()["id"], "correct": False, "response_ms": 5}
    await client.post(f"{API}/attempts", json=answer, headers=BOB)
    ann = {i["id"] for i in (await client.get(f"{API}/{table}", headers=ANN)).json()["items"]}
    bob = {i["id"] for i in (await client.get(f"{API}/{table}", headers=BOB)).json()["items"]}
    async with session.begin():
        rows = await session.scalar(text(f"select count(*) from {table}"))
    assert ann.isdisjoint(bob) and len(ann) + len(bob) == rows
