import asyncio
import io
import json
import logging
import signal
import time
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from httpx import AsyncClient

from app.api import system
from app.main import app, unready_on_sigterm
from app.repositories.cache import redis
from tests.conftest import ANN, PASSWORD

METRICS = {"Authorization": "Bearer test-metrics-token"}


class Captured(list[dict[str, Any]]):
    def __init__(self, stream: io.StringIO) -> None:
        super().__init__()
        self.stream = stream

    def read(self) -> "Captured":
        # кожен рядок — окремий JSON: json.loads падає на будь-якому іншому
        self[:] = [json.loads(line) for line in self.stream.getvalue().splitlines()]
        return self


@pytest.fixture
def logs() -> Iterator[Captured]:
    # той самий форматер, що й у stdout: перевіряється справжній рядок журналу
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.root.handlers[0].formatter)
    logging.root.addHandler(handler)
    yield Captured(stream)
    logging.root.removeHandler(handler)


async def test_every_line_is_json_with_utc_level_event(client: AsyncClient, logs: Captured) -> None:
    await client.get("/api/v1/decks", headers=ANN)
    done = [r for r in logs.read() if r["event"] == "request_finished"]
    assert done and done[0]["timestamp"].endswith("Z") and done[0]["level"] == "info"
    assert isinstance(done[0]["status"], int) and isinstance(done[0]["duration_ms"], float)
    assert done[0]["route"] == "/api/v1/decks"


async def test_password_never_reaches_the_log(client: AsyncClient, logs: Captured) -> None:
    await client.post(
        "/api/v1/auth/token", data={"username": "ann@example.com", "password": "secret123"}
    )
    await client.post(
        "/api/v1/auth/token", data={"username": "ann@example.com", "password": PASSWORD}
    )
    structlog.get_logger().info("probe", payload={"user": {"password": "secret123", "token": "t"}})
    text = json.dumps(logs.read(), ensure_ascii=False)
    assert "secret123" not in text and PASSWORD not in text
    probe = next(r for r in logs if r["event"] == "probe")
    assert probe["payload"]["user"] == {"password": "***", "token": "***"}  # другий рівень теж


async def test_request_id_chain(client: AsyncClient, logs: Captured) -> None:
    r = await client.get("/api/v1/decks", headers={**ANN, "X-Request-ID": "gw-1"})
    assert r.headers["x-request-id"] == "gw-1"  # ідентифікатор шлюза не перезаписується
    mine = [x for x in logs.read() if x.get("request_id") == "gw-1"]
    assert {"request_finished"} <= {x["event"] for x in mine}


async def test_metrics_use_route_template_and_are_closed(client: AsyncClient) -> None:
    for deck_id in (101, 102, 103):
        await client.get(f"/api/v1/decks/{deck_id}", headers=ANN)
    assert (await client.get("/metrics")).status_code == 404
    body = (await client.get("/metrics", headers=METRICS)).text
    assert 'path="/api/v1/decks/{deck_id}"' in body and 'path="/api/v1/decks/101"' not in body
    assert "db_pool_checked_out" in body and "http_request_duration_seconds_bucket" in body


async def test_livez_without_dependencies_and_readyz_reports_db(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def db_down() -> bool:
        return False

    monkeypatch.setattr(system, "ping", db_down)
    monkeypatch.setattr(system, "_checks", (0.0, {}))
    app.state.ready = True
    try:
        assert (await client.get("/livez")).status_code == 200
        r = await client.get("/readyz")
        assert r.status_code == 503 and r.json()["checks"]["db"] == "down"
    finally:
        app.state.ready = False
    assert (await client.get("/readyz")).json()["checks"] == {"app": "not_ready"}


async def test_readyz_checks_run_in_parallel(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def slow_db() -> bool:
        await asyncio.sleep(0.8)
        return True

    async def slow_redis() -> bool:
        await asyncio.sleep(0.8)
        return True

    monkeypatch.setattr(system, "ping", slow_db)
    monkeypatch.setattr(redis, "ping", slow_redis)
    monkeypatch.setattr(system, "_checks", (0.0, {}))
    app.state.ready = True
    try:
        start = time.perf_counter()
        assert (await client.get("/readyz")).status_code == 200
        assert time.perf_counter() - start < 1.2  # послідовно було б 1,6 с
    finally:
        app.state.ready = False


def test_sigterm_drops_readiness_before_uvicorn_handler() -> None:
    seen: list[bool] = []
    old = signal.signal(signal.SIGTERM, lambda *_: seen.append(app.state.ready))
    app.state.ready = True
    try:
        unready_on_sigterm(app)
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler)
        handler(signal.SIGTERM, None)
        assert seen == [False]  # обробник uvicorn викликано вже після зняття прапорця
    finally:
        signal.signal(signal.SIGTERM, old)
        app.state.ready = False
