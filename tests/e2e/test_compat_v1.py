from datetime import datetime
from typing import Any

from httpx import AsyncClient
from pydantic import BaseModel, ConfigDict

from tests.conftest import ANN

DECKS = "/api/v1/decks"


class OldClientDeck(BaseModel):
    # колода очима клієнта, зібраного до ЛР6: незнайомі поля ігнорує, а не відкидає
    model_config = ConfigDict(extra="ignore")

    id: int
    owner_id: int
    title: str
    description: str
    daily_goal: int
    new_per_day: int
    settings: dict[str, Any]
    archived: bool
    card_slots: int
    created_at: datetime


async def test_old_client_still_reads_v1_deck(client: AsyncClient) -> None:
    created = await client.post(DECKS, json={"title": "Compat"}, headers=ANN)
    deck = OldClientDeck.model_validate(created.json())
    patched = await client.patch(f"{DECKS}/{deck.id}", json={"archived": True}, headers=ANN)
    old = OldClientDeck.model_validate(patched.json())
    assert (old.title, old.archived, old.daily_goal) == ("Compat", True, 20)
    listed = (await client.get(DECKS, headers=ANN)).json()["items"]
    assert [OldClientDeck.model_validate(d).id for d in listed] == [deck.id]


async def test_new_field_is_visible_to_new_clients(client: AsyncClient) -> None:
    created = (await client.post(DECKS, json={"title": "Compat"}, headers=ANN)).json()
    assert created["archived_at"] is None
    patched = await client.patch(f"{DECKS}/{created['id']}", json={"archived": True}, headers=ANN)
    assert datetime.fromisoformat(patched.json()["archived_at"])
