import re
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.db import get_session
from app.main import app
from tests.conftest import ANN

DECKS = "/api/v1/decks"

PROBLEM = "application/problem+json"


async def test_request_id_kept_or_generated(client: AsyncClient) -> None:
    sent = await client.get("/api/v1/decks/999999", headers={**ANN, "X-Request-ID": "probe-42"})
    assert sent.headers["x-request-id"] == "probe-42"
    assert sent.json()["instance"] == "urn:flashcards:case:probe-42"
    fresh = await client.get("/api/v1/decks/999999", headers=ANN)
    assert re.fullmatch(r"[0-9a-f]{12}", fresh.headers["x-request-id"])
    # перевід рядка в чужому ідентифікаторі підробив би запис журналу: замінюємо своїм
    evil = await client.get("/health", headers={"X-Request-ID": "a b\tc"})
    assert re.fullmatch(r"[0-9a-f]{12}", evil.headers["x-request-id"])


@pytest.fixture
async def unsafe(client: AsyncClient) -> AsyncIterator[AsyncClient]:
    # обробник Exception у тесті видно лише без перекидання винятку з застосунку
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def a_deck(client: AsyncClient, title: str = "Errors") -> int:
    return int((await client.post(DECKS, json={"title": title}, headers=ANN)).json()["id"])


@pytest.mark.parametrize(
    ("method", "url", "headers", "body", "status", "tail"),
    [
        ("GET", "/api/v1/decks/abc", ANN, None, 422, "validation"),
        ("GET", "/api/v1/nowhere", {}, None, 404, "not-found"),
        ("DELETE", "/health", {}, None, 405, "method-not-allowed"),
        ("GET", DECKS, {}, None, 401, "unauthorized"),
        ("DELETE", "/api/v1/admin/decks/1", ANN, None, 403, "forbidden"),
        ("GET", f"{DECKS}/999999", ANN, None, 404, "not-found"),
        ("PATCH", f"{DECKS}/1", ANN, {}, 400, "empty-update"),
    ],
)
async def test_every_error_is_problem_json(
    client: AsyncClient,
    method: str,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any] | None,
    status: int,
    tail: str,
) -> None:
    r = await client.request(method, url, headers=headers, json=body)
    assert r.status_code == status
    assert r.headers["content-type"] == PROBLEM
    assert r.json()["type"] == f"https://flashcards.example/problems/{tail}"
    assert r.json()["status"] == status


async def test_validation_lists_bad_fields(client: AsyncClient) -> None:
    # ValueError з model_validator у ctx: без jsonable_encoder обробник сам упав би з 500
    bad = {"title": "", "daily_goal": 5, "new_per_day": 9}
    r = await client.post(DECKS, json=bad, headers=ANN)
    assert r.status_code == 422 and r.headers["content-type"] == PROBLEM
    assert [e["loc"] for e in r.json()["errors"]] == [["body", "title"]]
    assert {"type", "title", "detail"} <= r.json().keys()
    rule = await client.post(
        DECKS, json={"title": "x", "daily_goal": 5, "new_per_day": 9}, headers=ANN
    )
    assert rule.status_code == 422 and rule.json()["errors"][0]["type"] == "value_error"


async def test_broken_json_body_is_422_problem(client: AsyncClient) -> None:
    r = await client.post(
        DECKS, content=b'{"title": ', headers={**ANN, "Content-Type": "application/json"}
    )
    assert r.status_code == 422 and r.headers["content-type"] == PROBLEM
    assert {"type", "title", "detail"} <= r.json().keys()


async def test_rule_409_carries_own_fields(client: AsyncClient) -> None:
    deck_id = await a_deck(client)
    dup = await client.post(DECKS, json={"title": "errors"}, headers=ANN)
    assert dup.status_code == 409 and dup.headers["content-type"] == PROBLEM
    assert dup.json()["type"].endswith("/duplicate") and dup.json()["field"] == "title"
    assert dup.json()["title"] and dup.json()["detail"]
    await client.patch(f"{DECKS}/{deck_id}", json={"archived": True}, headers=ANN)
    card = {"front": "q", "back": "a"}
    archived = await client.post(f"{DECKS}/{deck_id}/cards", json=card, headers=ANN)
    assert archived.status_code == 409 and archived.json()["deck_id"] == deck_id
    assert archived.json()["title"] == "Колода в архіві"  # без чисел: однаковий для всіх випадків


async def test_crash_is_500_without_traceback(
    unsafe: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    async def boom() -> None:
        raise ZeroDivisionError("секретна деталь із бази")

    app.add_api_route("/boom-test", boom)
    try:
        r = await unsafe.get("/boom-test", headers={"X-Request-ID": "crash-1"})
        own_id = await unsafe.get("/boom-test")  # ідентифікатор генерує сервер: 12 знаків
    finally:
        app.router.routes.pop()
    assert len(own_id.content) < 200  # ЛР10: коротке тіло без технічних подробиць
    assert r.status_code == 500 and r.headers["content-type"] == PROBLEM
    assert "Traceback" not in r.text and "секретна" not in r.text and "ZeroDivision" not in r.text
    assert r.json()["instance"] == "urn:flashcards:case:crash-1"
    assert "crash-1" in caplog.text and "ZeroDivisionError" in caplog.text  # трасування — у журналі


async def test_db_down_is_503_with_retry_after(unsafe: AsyncClient) -> None:
    async def no_db() -> AsyncIterator[None]:
        raise ConnectionRefusedError("connect call failed")
        yield

    app.dependency_overrides[get_session] = no_db
    r = await unsafe.get(DECKS, headers=ANN)
    assert r.status_code == 503 and r.headers["content-type"] == PROBLEM
    assert r.headers["retry-after"] == "5"


async def test_file_error_in_code_stays_500(unsafe: AsyncClient) -> None:
    # OSError не від бази — баг коду: 500 з трасуванням у журналі, а не «повторіть пізніше»
    async def broken() -> None:
        raise FileNotFoundError("templates/missing.html")

    app.add_api_route("/broken-test", broken)
    try:
        r = await unsafe.get("/broken-test")
    finally:
        app.router.routes.pop()
    assert r.status_code == 500 and "retry-after" not in r.headers


async def test_lab1_routes_only_for_admin(client: AsyncClient) -> None:
    # прихований з документа маршрут не захищений: /hash без перевірки — 0.2 с CPU на запит
    assert (await client.get("/hash", params={"text": "x"})).status_code == 401
    assert (await client.get("/hash", params={"text": "x"}, headers=ANN)).status_code == 403
    assert (await client.get("/health")).status_code == 200
    assert "/hash" not in app.openapi()["paths"] and "/readyz" not in app.openapi()["paths"]


@pytest.mark.parametrize(
    "raw",
    [
        '{"title": "a\\u0000b"}',
        '{"title": "\\ud800"}',
        '{"title": "x", "settings": {"k": NaN}}',
        '{"title": "x", "settings": {"\\u0000": 1}}',
    ],
    ids=["nul", "lone-surrogate", "nan", "nul-key"],
)
async def test_unstorable_input_is_422_not_500(client: AsyncClient, raw: str) -> None:
    # знахідки schemathesis: такі рядки й числа база не зберігає, драйвер падав з 500
    headers = {**ANN, "Content-Type": "application/json"}
    r = await client.post("/api/v2/decks", content=raw.encode(), headers=headers)
    assert r.status_code == 422 and r.headers["content-type"] == PROBLEM


async def test_unix_time_is_not_a_date(client: AsyncClient) -> None:
    r = await client.get(DECKS, params={"created_after": "0.5"}, headers=ANN)
    assert r.status_code == 422


BODIES = [(b'{"title": ', 422), (b'{"title":"\xff"}', 400)]


@pytest.mark.parametrize(("raw", "status"), BODIES, ids=["bad-json", "bad-utf8"])
async def test_unparseable_body_codes_match_spec(
    client: AsyncClient, raw: bytes, status: int
) -> None:
    # 400 у spec.json лише на битий UTF-8; синтаксично хибний JSON — 422
    headers = {**ANN, "Content-Type": "application/json"}
    r = await client.post(DECKS, content=raw, headers=headers)
    assert r.status_code == status and r.headers["content-type"] == PROBLEM
    assert {"type", "title", "status", "detail"} <= r.json().keys()
