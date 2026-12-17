import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ANN, BOB


async def deck_with_card(client: AsyncClient) -> tuple[int, int]:
    deck = (await client.post("/api/v1/decks", json={"title": "EN"}, headers=ANN)).json()
    card = await client.post(
        f"/api/v1/decks/{deck['id']}/cards", json={"front": "run", "back": "бігти"}, headers=ANN
    )
    return int(deck["id"]), int(card.json()["id"])


async def test_duplicate_front_in_deck_is_409(client: AsyncClient) -> None:
    deck_id, _ = await deck_with_card(client)
    r = await client.post(
        f"/api/v1/decks/{deck_id}/cards", json={"front": "run", "back": "інше"}, headers=ANN
    )
    assert r.status_code == 409


async def test_archived_deck_rejects_changes_with_409(client: AsyncClient) -> None:
    deck_id, card_id = await deck_with_card(client)
    await client.patch(f"/api/v1/decks/{deck_id}", json={"archived": True}, headers=ANN)
    new_card = await client.post(
        f"/api/v1/decks/{deck_id}/cards", json={"front": "go", "back": "йти"}, headers=ANN
    )
    answer = {"card_id": card_id, "correct": True, "response_ms": 1000}
    attempt = await client.post("/api/v1/attempts", json=answer, headers=ANN)
    assert (new_card.status_code, attempt.status_code) == (409, 409)


async def test_nested_list_equals_filter(client: AsyncClient) -> None:
    deck_id, _ = await deck_with_card(client)
    nested = await client.get(f"/api/v1/decks/{deck_id}/cards", headers=ANN)
    flat = await client.get("/api/v1/cards", params={"deck_id": deck_id}, headers=ANN)
    assert nested.json()["items"] == flat.json()["items"] != []


async def test_foreign_objects_are_404(client: AsyncClient) -> None:
    deck_id, card_id = await deck_with_card(client)
    answer = {"card_id": card_id, "correct": True, "response_ms": 1000}
    attempt_id = (await client.post("/api/v1/attempts", json=answer, headers=ANN)).json()["id"]
    for url in (f"/decks/{deck_id}", f"/cards/{card_id}", f"/attempts/{attempt_id}"):
        assert (await client.get(f"/api/v1{url}", headers=BOB)).status_code == 404
    assert (await client.post("/api/v1/attempts", json=answer, headers=BOB)).status_code == 404
    # чужий DELETE нічого не видаляє, хоч і відповідає 204
    assert (await client.delete(f"/api/v1/decks/{deck_id}", headers=BOB)).status_code == 204
    assert (await client.get(f"/api/v1/decks/{deck_id}", headers=ANN)).status_code == 200
    assert (await client.delete(f"/api/v1/cards/{card_id}", headers=BOB)).status_code == 204
    assert (await client.get(f"/api/v1/cards/{card_id}", headers=ANN)).status_code == 200
    # змінити чуже теж не можна: та сама 404, що й для відсутнього id
    for method, url, body in (
        ("PATCH", f"/decks/{deck_id}", {"title": "чуже"}),
        ("PATCH", f"/cards/{card_id}", {"back": "чуже"}),
        ("POST", f"/decks/{deck_id}/cards", {"front": "чуже", "back": "x"}),
        ("GET", f"/decks/{deck_id}/cards", None),
    ):
        r = await client.request(method, f"/api/v1{url}", json=body, headers=BOB)
        assert r.status_code == 404, f"{method} {url}"


async def test_conflict_after_insert_rolls_back(client: AsyncClient, session: AsyncSession) -> None:
    deck_id, _ = await deck_with_card(client)
    state = text("select count(*), (select card_slots from decks where id = :id) from cards")
    async with session.begin():
        before = (await session.execute(state, {"id": deck_id})).one()
    # take_slot уже зменшив card_slots, потім INSERT упав на унікальному індексі — відкочено обидва
    dup = {"front": "run", "back": "інше"}
    r = await client.post(f"/api/v1/decks/{deck_id}/cards", json=dup, headers=ANN)
    assert r.status_code == 409
    async with session.begin():
        assert (await session.execute(state, {"id": deck_id})).one() == before


BIG = 2**31  # перший id за межею PostgreSQL integer


@pytest.mark.parametrize(
    ("method", "url", "body", "user"),
    [
        ("GET", f"/decks/{BIG}", None, "2"),
        ("GET", f"/cards?deck_id={BIG}", None, "2"),
        ("GET", f"/attempts?card_id={BIG}", None, "2"),
        ("POST", "/attempts", {"card_id": BIG, "correct": True, "response_ms": 1}, "2"),
        ("GET", "/decks", None, str(BIG)),
    ],
    ids=["path", "query-deck", "query-card", "body", "header"],
)
async def test_id_beyond_integer_is_422(
    client: AsyncClient, method: str, url: str, body: dict[str, object] | None, user: str
) -> None:
    r = await client.request(method, f"/api/v1{url}", json=body, headers={"X-User-Id": user})
    assert r.status_code == 422
