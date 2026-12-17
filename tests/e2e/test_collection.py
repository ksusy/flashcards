from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import ANN, BOB

URL = "/api/v1/decks"


async def seed(client: AsyncClient, *titles: str) -> list[dict[str, Any]]:
    return [(await client.post(URL, json={"title": t}, headers=ANN)).json() for t in titles]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": 1_000_000},
        {"offset": -1},
        {"offset": 10_001},
        {"sort": "id; drop table"},
        {"expand": "secret"},
        {"created_after": "2026-01-01T00:00:00"},
    ],
    ids=[
        "limit-0",
        "limit-101",
        "limit-ceiling",
        "negative-offset",
        "offset-10001",
        "sort-injection",
        "unknown-param",
        "naive-datetime",
    ],
)
async def test_bad_query_is_422(client: AsyncClient, params: dict[str, Any]) -> None:
    assert (await client.get(URL, params=params, headers=ANN)).status_code == 422


@pytest.mark.parametrize("params", [{"limit": 1}, {"limit": 100, "offset": 10_000}])
async def test_edge_query_is_200(client: AsyncClient, params: dict[str, Any]) -> None:
    assert (await client.get(URL, params=params, headers=ANN)).status_code == 200


async def test_envelope_and_empty_result(client: AsyncClient) -> None:
    r = await client.get(URL, params={"q": "немає"}, headers=ANN)
    assert r.status_code == 200
    empty = {"items": [], "total": 0, "limit": 20, "offset": 0, "next_cursor": None}
    assert r.json() == empty


async def test_pages_do_not_overlap(client: AsyncClient) -> None:
    await seed(client, "b", "a", "c", "a2", "d")
    pages = [
        (
            await client.get(URL, params={"sort": "title", "limit": 2, "offset": o}, headers=ANN)
        ).json()["items"]
        for o in (0, 2, 4)
    ]
    ids = [d["id"] for page in pages for d in page]
    assert len(ids) == len(set(ids)) == 5  # кожна колода рівно на одній сторінці


async def test_sort_and_stable_pages(client: AsyncClient) -> None:
    await seed(client, "b", "a", "c", "a2")
    r = await client.get(URL, params={"sort": "-title", "limit": 2, "offset": 1}, headers=ANN)
    again = await client.get(URL, params={"sort": "-title", "limit": 2, "offset": 1}, headers=ANN)
    assert [d["title"] for d in r.json()["items"]] == ["b", "a2"]
    assert r.json() == again.json()
    assert r.json()["total"] == 4


async def test_filters_archived_false_and_created_after(
    client: AsyncClient, session: AsyncSession
) -> None:
    first, second = await seed(client, "old", "new")
    # тест — одна транзакція, а now() — час її початку: «стару» колоду зсуваємо в минуле
    old = "update decks set created_at = created_at - interval '1 day' where id = :id"
    async with session.begin():
        await session.execute(text(old), {"id": first["id"]})
    first = (await client.get(f"{URL}/{first['id']}", headers=ANN)).json()
    await client.patch(f"{URL}/{first['id']}", json={"archived": True}, headers=ANN)
    active = await client.get(URL, params={"archived": False}, headers=ANN)
    assert [d["title"] for d in active.json()["items"]] == ["new"]
    later = await client.get(URL, params={"created_after": first["created_at"]}, headers=ANN)
    assert [d["title"] for d in later.json()["items"]] == ["new"]
    future = datetime(2100, 1, 1, tzinfo=UTC).isoformat()
    assert (await client.get(URL, params={"created_after": future}, headers=ANN)).json()[
        "total"
    ] == 0


async def test_collection_shows_only_own(client: AsyncClient) -> None:
    await seed(client, "mine")
    assert (await client.get(URL, headers=BOB)).json()["total"] == 0
