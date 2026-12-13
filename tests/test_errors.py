import re

from httpx import AsyncClient

from tests.conftest import ANN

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
