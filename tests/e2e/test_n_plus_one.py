from httpx import AsyncClient

from tests.conftest import ANN


async def test_deck_list_queries_do_not_grow_with_page(
    client: AsyncClient, statements: list[str]
) -> None:
    for i in range(5):
        deck = (await client.post("/api/v1/decks", json={"title": f"D{i}"}, headers=ANN)).json()
        card = {"front": "run", "back": "бігти"}
        await client.post(f"/api/v1/decks/{deck['id']}/cards", json=card, headers=ANN)
    statements.clear()
    r = await client.get("/api/v1/decks", params={"limit": 50}, headers=ANN)
    assert [d["cards_count"] for d in r.json()["items"]] == [1] * 5
    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    # користувач, total і сторінка з кількістю карток — незалежно від розміру сторінки
    assert len(selects) <= 3, selects
