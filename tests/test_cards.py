from httpx import AsyncClient

from tests.conftest import ANN


async def test_card_in_deck_and_canonical_url(client: AsyncClient) -> None:
    deck = (await client.post("/api/v1/decks", json={"title": "EN"}, headers=ANN)).json()
    r = await client.post(
        f"/api/v1/decks/{deck['id']}/cards", json={"front": " run ", "back": "бігти"}, headers=ANN
    )
    assert r.status_code == 201
    card = r.json()
    assert card["front"] == "run"
    assert (await client.get(r.headers["location"], headers=ANN)).json() == card
    listed = await client.get(f"/api/v1/decks/{deck['id']}/cards", headers=ANN)
    assert listed.json()["items"] == [card]


async def test_deck_delete_removes_its_cards(client: AsyncClient) -> None:
    deck = (await client.post("/api/v1/decks", json={"title": "EN"}, headers=ANN)).json()
    r = await client.post(
        f"/api/v1/decks/{deck['id']}/cards", json={"front": "a", "back": "b"}, headers=ANN
    )
    await client.delete(f"/api/v1/decks/{deck['id']}", headers=ANN)
    assert (await client.get(r.headers["location"], headers=ANN)).status_code == 404


async def test_card_in_unknown_deck_is_404(client: AsyncClient) -> None:
    r = await client.post("/api/v1/decks/999/cards", json={"front": "a", "back": "b"}, headers=ANN)
    assert r.status_code == 404
