from httpx import AsyncClient

from tests.conftest import ADMIN


async def test_health(client: AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert "x-process-time" in r.headers


async def test_sync_and_async_wait(client: AsyncClient) -> None:
    for path in ("/sync", "/async"):
        r = await client.get(path, headers=ADMIN)
        assert r.json() == {"waited": 0.2}
        assert float(r.headers["x-process-time"]) >= 200


async def test_hash_same_in_thread(client: AsyncClient) -> None:
    direct = await client.get("/hash", params={"text": "abc"}, headers=ADMIN)
    threaded = await client.get("/hash-thread", params={"text": "abc"}, headers=ADMIN)
    assert direct.json() == threaded.json()
    assert "x-cpu-share" in direct.headers
