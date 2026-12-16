from collections.abc import Awaitable, Callable

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Card, Deck
from tests.conftest import ANN


async def test_cursor_walk_returns_every_attempt_once(
    client: AsyncClient,
    session: AsyncSession,
    make_deck: Callable[..., Awaitable[Deck]],
    make_card: Callable[..., Awaitable[Card]],
) -> None:
    card = await make_card(await make_deck())
    answer = {"card_id": card.id, "correct": True, "response_ms": 5}
    for _ in range(45):
        await client.post("/api/v1/attempts", json=answer, headers=ANN)
    # тест — одна транзакція: у всіх 45 спроб однаковий answered_at, тож ключ тримається лише на id
    async with session.begin():
        assert await session.scalar(text("select count(distinct answered_at) from attempts")) == 1
    seen: list[int] = []
    params: dict[str, str | int] = {"limit": 10}
    while True:
        page = (await client.get("/api/v1/attempts", params=params, headers=ANN)).json()
        seen += [a["id"] for a in page["items"]]
        if page["next_cursor"] is None:
            break
        params = {"limit": 10, "cursor": page["next_cursor"]}
    async with session.begin():
        total = await session.scalar(text("select count(*) from attempts"))
    assert len(seen) == len(set(seen)) == total == 45


async def test_bad_cursor_and_cursor_with_offset_are_422(client: AsyncClient) -> None:
    bad = await client.get("/api/v1/attempts", params={"cursor": "не-курсор"}, headers=ANN)
    both = await client.get(
        "/api/v1/attempts", params={"cursor": "MjAyNi0wMS0wMXwx", "offset": 5}, headers=ANN
    )
    assert (bad.status_code, both.status_code) == (422, 422)
