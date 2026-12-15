from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient

from app.clients.dictionary import BASE, FreeDictionary, get_dictionary
from app.main import app
from app.models import Card, Deck
from tests.conftest import ANN

ENTRY = [{"meanings": [{"definitions": [{"definition": "to move swiftly on foot"}]}]}]


class Found:
    async def define(self, word: str) -> str | None:
        return f"значення {word}"


class Slow:
    # підміна, яка вміє поводитися погано: інакше шлях збою не виконається до продакшну
    async def define(self, word: str) -> str | None:
        raise httpx.ReadTimeout("словник не відповів")


@pytest.fixture
async def card_url(
    make_deck: Callable[..., Awaitable[Deck]], make_card: Callable[..., Awaitable[Card]]
) -> str:
    card = await make_card(await make_deck(), front="run")
    return f"/api/v1/cards/{card.id}/definition"


@pytest.fixture
async def unsafe(client: AsyncClient) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def test_definition_from_dictionary(client: AsyncClient, card_url: str) -> None:
    app.dependency_overrides[get_dictionary] = Found
    r = await client.get(card_url, headers=ANN)
    assert r.status_code == 200 and r.json() == {"word": "run", "definition": "значення run"}


async def test_dictionary_timeout_is_503(unsafe: AsyncClient, card_url: str) -> None:
    app.dependency_overrides[get_dictionary] = Slow
    r = await unsafe.get(card_url, headers=ANN)
    assert r.status_code == 503 and r.headers["retry-after"] == "5"
    assert r.headers["content-type"] == "application/problem+json" and "Traceback" not in r.text


async def test_real_client_hits_documented_url_and_times_out_as_503(
    unsafe: AsyncClient, card_url: str
) -> None:
    # справжній FreeDictionary, перехоплюється лише адреса: клієнт формує саме документований шлях
    with respx.mock(assert_all_called=True) as mock:
        mock.get(f"{BASE}/run").mock(side_effect=httpx.ReadTimeout("timeout"))
        r = await unsafe.get(card_url, headers=ANN)
    assert r.status_code == 503


async def test_free_dictionary_parses_answer_and_unknown_word() -> None:
    with respx.mock(assert_all_called=True) as mock:
        mock.get(f"{BASE}/run").respond(200, json=ENTRY)
        mock.get(f"{BASE}/qwzx").respond(404, json={"title": "No Definitions Found"})
        assert await FreeDictionary().define("run") == "to move swiftly on foot"
        assert await FreeDictionary().define("qwzx") is None


async def test_unexpected_dictionary_answer_is_503(unsafe: AsyncClient, card_url: str) -> None:
    with respx.mock(assert_all_called=True) as mock:
        mock.get(f"{BASE}/run").respond(200, json=[])  # чужий API змінив формат
        r = await unsafe.get(card_url, headers=ANN)
    assert r.status_code == 503 and r.headers["retry-after"] == "5"
