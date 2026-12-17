from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert "x-process-time" in r.headers


def test_sync_and_async_wait() -> None:
    for path in ("/sync", "/async"):
        r = client.get(path)
        assert r.json() == {"waited": 0.2}
        assert float(r.headers["x-process-time"]) >= 200


def test_hash_same_in_thread() -> None:
    direct = client.get("/hash", params={"text": "abc"})
    threaded = client.get("/hash-thread", params={"text": "abc"})
    assert direct.json() == threaded.json()
    assert "x-cpu-share" in direct.headers
