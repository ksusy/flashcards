from datetime import datetime
from typing import Any

from httpx import AsyncClient
from pydantic import BaseModel, ConfigDict

from tests.conftest import ANN

DECKS = "/api/v1/decks"


class OldClientCard(BaseModel):
    # картка очима клієнта, зібраного до ЛР6: незнайомі поля ігнорує, а не відкидає
    model_config = ConfigDict(extra="ignore")

    id: int
    deck_id: int
    front: str
    back: str


async def make_card(client: AsyncClient) -> dict[str, Any]:
    deck = (await client.post(DECKS, json={"title": "Compat"}, headers=ANN)).json()
    body = {"front": "run", "back": "бігти"}
    r = await client.post(f"{DECKS}/{deck['id']}/cards", json=body, headers=ANN)
    card: dict[str, Any] = r.json()
    return card


async def test_old_client_still_reads_v1_card(client: AsyncClient) -> None:
    card = OldClientCard.model_validate(await make_card(client))
    got = await client.get(f"/api/v1/cards/{card.id}", headers=ANN)
    assert OldClientCard.model_validate(got.json()) == card
    listed = (await client.get(f"{DECKS}/{card.deck_id}/cards", headers=ANN)).json()["items"]
    assert [OldClientCard.model_validate(c).id for c in listed] == [card.id]


async def test_new_field_is_visible_to_new_clients(client: AsyncClient) -> None:
    created = await make_card(client)
    assert datetime.fromisoformat(str(created["created_at"]))
