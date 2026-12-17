from httpx import AsyncClient

from tests.conftest import ADMIN, ANN

DECK = {"title": "Іспанська A1", "daily_goal": 30, "new_per_day": 5}
PUBLIC = {"id", "owner_id", "title", "description", "daily_goal", "new_per_day", "created_at"}


async def create(client: AsyncClient, **extra: object) -> dict[str, object]:
    r = await client.post("/api/v1/decks", json={**DECK, **extra}, headers=ANN)
    assert r.status_code == 201, r.text
    return dict(r.json())


async def test_create_returns_201_location_and_public_fields(client: AsyncClient) -> None:
    r = await client.post("/api/v1/decks", json=DECK, headers=ANN)
    assert r.status_code == 201
    body = r.json()
    assert r.headers["location"] == f"/api/v1/decks/{body['id']}"
    assert set(body) == {
        "id",
        "owner_id",
        "title",
        "description",
        "daily_goal",
        "new_per_day",
        "created_at",
    }
    assert body["owner_id"] == 2


async def test_owner_id_in_body_is_rejected(client: AsyncClient) -> None:
    r = await client.post("/api/v1/decks", json={**DECK, "owner_id": 1}, headers=ANN)
    assert r.status_code == 422
    assert r.json()["detail"][0]["type"] == "extra_forbidden"


async def test_bounds_give_422_with_all_fields(client: AsyncClient) -> None:
    bad = {"title": "   ", "daily_goal": 0, "new_per_day": 101}
    r = await client.post("/api/v1/decks", json=bad, headers=ANN)
    assert r.status_code == 422
    assert {e["loc"][-1] for e in r.json()["detail"]} == {"title", "daily_goal", "new_per_day"}


async def test_model_validator_new_not_above_goal(client: AsyncClient) -> None:
    r = await client.post("/api/v1/decks", json={**DECK, "new_per_day": 40}, headers=ANN)
    assert r.status_code == 422
    assert "new_per_day" in r.text


async def test_title_is_normalized(client: AsyncClient) -> None:
    body = await create(client, title="  Іспанська   A2 ")
    assert body["title"] == "Іспанська A2"


async def test_duplicate_title_is_409(client: AsyncClient) -> None:
    await create(client)
    r = await client.post("/api/v1/decks", json={**DECK, "title": "іспанська a1"}, headers=ANN)
    assert r.status_code == 409


async def test_unknown_id_is_404(client: AsyncClient) -> None:
    r = await client.get("/api/v1/decks/999", headers=ANN)
    assert r.status_code == 404


async def test_patch_keeps_unsent_fields(client: AsyncClient) -> None:
    deck = await create(client)
    r = await client.patch(f"/api/v1/decks/{deck['id']}", json={"daily_goal": 50}, headers=ANN)
    assert r.status_code == 200
    assert r.json() == {**deck, "daily_goal": 50}


async def test_patch_explicit_null_is_422(client: AsyncClient) -> None:
    deck = await create(client)
    r = await client.patch(f"/api/v1/decks/{deck['id']}", json={"title": None}, headers=ANN)
    assert r.status_code == 422
    assert (await client.get(f"/api/v1/decks/{deck['id']}", headers=ANN)).json() == deck


async def test_patch_empty_object_is_400(client: AsyncClient) -> None:
    deck = await create(client)
    r = await client.patch(f"/api/v1/decks/{deck['id']}", json={}, headers=ANN)
    assert r.status_code == 400


async def test_patch_checks_rule_against_stored_value(client: AsyncClient) -> None:
    deck = await create(client)
    r = await client.patch(f"/api/v1/decks/{deck['id']}", json={"daily_goal": 3}, headers=ANN)
    assert r.status_code == 409


async def test_delete_is_204_without_body(client: AsyncClient) -> None:
    deck = await create(client)
    r = await client.delete(f"/api/v1/decks/{deck['id']}", headers=ANN)
    assert r.status_code == 204
    assert r.content == b""
    assert (await client.get(f"/api/v1/decks/{deck['id']}", headers=ANN)).status_code == 404


async def test_limit_bounds(client: AsyncClient) -> None:
    for limit in (0, 101):
        r = await client.get("/api/v1/decks", params={"limit": limit}, headers=ANN)
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["query", "limit"]


async def test_list_filters_by_q(client: AsyncClient) -> None:
    await create(client)
    await create(client, title="Німецька")
    r = await client.get("/api/v1/decks", params={"q": "нім"}, headers=ANN)
    assert [d["title"] for d in r.json()] == ["Німецька"]


async def test_no_user_header_is_401(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/decks")).status_code == 401


async def test_admin_router_is_protected(client: AsyncClient) -> None:
    deck = await create(client)
    url = f"/api/v1/admin/decks/{deck['id']}"
    assert (await client.delete(url)).status_code == 401
    assert (await client.delete(url, headers=ANN)).status_code == 403
    assert (await client.delete(url, headers=ADMIN)).status_code == 204
