from collections.abc import Awaitable, Callable

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Card, Deck
from tests.conftest import ADMIN, ANN
from tests.e2e.test_auth import login, refresh

MakeDeck = Callable[..., Awaitable[Deck]]
MakeCard = Callable[..., Awaitable[Card]]


async def test_empty_patch_of_card_is_400(
    client: AsyncClient, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    card = await make_card(await make_deck())
    r = await client.patch(f"/api/v1/cards/{card.id}", json={}, headers=ANN)
    assert r.status_code == 400 and r.json()["type"].endswith("/empty-update")


async def test_empty_patch_of_deck_v2_is_400(client: AsyncClient, make_deck: MakeDeck) -> None:
    deck = await make_deck()
    r = await client.patch(f"/api/v2/decks/{deck.id}", json={}, headers=ANN)
    assert r.status_code == 400 and r.json()["type"].endswith("/empty-update")


async def test_null_in_card_update_is_422(
    client: AsyncClient, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    card = await make_card(await make_deck())
    r = await client.patch(f"/api/v1/cards/{card.id}", json={"front": None}, headers=ANN)
    assert r.status_code == 422


async def test_admin_deletes_any_card(
    client: AsyncClient, make_deck: MakeDeck, make_card: MakeCard
) -> None:
    card_id = (await make_card(await make_deck())).id
    r = await client.delete(f"/api/v1/admin/cards/{card_id}", headers=ADMIN)
    assert r.status_code == 204
    assert (await client.get(f"/api/v1/cards/{card_id}", headers=ANN)).status_code == 404


async def test_refresh_of_deactivated_account_is_401(
    client: AsyncClient, session: AsyncSession
) -> None:
    token = (await login(client, "ann@example.com")).json()["refresh_token"]
    async with session.begin():
        await session.execute(
            text("update users set is_active = false where email = 'ann@example.com'")
        )
    assert (await refresh(client, token)).status_code == 401
