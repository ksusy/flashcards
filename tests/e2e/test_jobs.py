import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.jobs import get_enqueue
from app.main import app
from app.models import Deck
from tests.conftest import ANN, BOB

TEXT = {"text": "correr — бігти\ncomer — їсти"}


@pytest.fixture
async def sent(client: AsyncClient) -> AsyncIterator[list[uuid.UUID]]:
    # брокер — межа системи: у тестах повідомлення лише записуються
    messages: list[uuid.UUID] = []
    app.dependency_overrides[get_enqueue] = lambda: messages.append
    yield messages


async def test_generate_is_accepted_with_location(
    client: AsyncClient, sent: list[uuid.UUID], make_deck: Callable[..., Awaitable[Deck]]
) -> None:
    deck = await make_deck()
    key = uuid.uuid4()
    r = await client.post(
        f"/api/v1/decks/{deck.id}/generations",
        json=TEXT,
        headers={**ANN, "Idempotency-Key": str(key)},
    )
    assert r.status_code == 202 and r.json()["state"] == "queued"
    assert r.headers["location"] == f"/api/v1/jobs/{key}" and sent == [key]
    status = await client.get(r.headers["location"], headers=ANN)
    assert status.json()["id"] == str(key) and status.json()["result"] is None
    assert (await client.get(r.headers["location"], headers=BOB)).status_code == 404  # чужа задача


async def test_same_key_gives_one_job_and_one_message(
    client: AsyncClient,
    session: AsyncSession,
    sent: list[uuid.UUID],
    make_deck: Callable[..., Awaitable[Deck]],
) -> None:
    deck = await make_deck()
    headers = {**ANN, "Idempotency-Key": str(uuid.uuid4())}
    url = f"/api/v1/decks/{deck.id}/generations"
    first, again = [await client.post(url, json=TEXT, headers=headers) for _ in range(2)]
    assert (first.status_code, again.status_code) == (202, 202)
    assert first.json()["id"] == again.json()["id"] and len(sent) == 1
    async with session.begin():
        assert await session.scalar(text("select count(*) from jobs")) == 1
    other = await client.post(url, json={"text": "a — b"}, headers=headers)
    assert other.status_code == 409 and other.json()["type"].endswith("/idempotency-key-reused")


async def test_key_must_be_uuid(
    client: AsyncClient, make_deck: Callable[..., Awaitable[Deck]]
) -> None:
    deck = await make_deck()
    r = await client.post(
        f"/api/v1/decks/{deck.id}/generations", json=TEXT, headers={**ANN, "Idempotency-Key": "k-1"}
    )
    assert r.status_code == 422
