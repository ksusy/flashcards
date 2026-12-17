from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import admin
from app.main import app
from tests.conftest import ADMIN, ANN, BOB, MOD

DECKS = "/api/v1/decks"


async def ann_deck(client: AsyncClient) -> int:
    return int((await client.post(DECKS, json={"title": "Ann"}, headers=ANN)).json()["id"])


async def test_moderator_reads_any_deck_but_cannot_change_it(client: AsyncClient) -> None:
    deck_id = await ann_deck(client)
    assert (await client.get(f"{DECKS}/{deck_id}", headers=MOD)).status_code == 200
    titles = [d["title"] for d in (await client.get(DECKS, headers=MOD)).json()["items"]]
    assert "Ann" in titles
    # ширше читання не дає права змінювати: умова власника на записі лишається
    patch = await client.patch(f"{DECKS}/{deck_id}", json={"title": "x"}, headers=MOD)
    assert patch.status_code == 404
    assert (await client.delete(f"{DECKS}/{deck_id}", headers=MOD)).status_code == 404
    assert (await client.get(f"{DECKS}/{deck_id}", headers=ANN)).status_code == 200


async def test_admin_routes_only_for_admin(client: AsyncClient) -> None:
    deck_id = await ann_deck(client)
    url = f"/api/v1/admin/decks/{deck_id}"
    for headers in (ANN, BOB, MOD):
        assert (await client.delete(url, headers=headers)).status_code == 403
    assert (await client.delete(url, headers=ADMIN)).status_code == 204


async def test_new_admin_route_is_closed_without_own_check(client: AsyncClient) -> None:
    # новий маршрут у роутері з тими самими залежностями, без жодної власної перевірки
    router = APIRouter(dependencies=admin.router.dependencies)

    @router.get("/probe")
    async def probe() -> dict[str, str]:
        return {"ok": "yes"}

    probe_app = FastAPI()
    probe_app.exception_handlers.update(app.exception_handlers)  # ті самі відповіді problem+json
    probe_app.include_router(router)
    probe_app.dependency_overrides = app.dependency_overrides  # та сама тестова сесія
    async with AsyncClient(transport=ASGITransport(app=probe_app), base_url="http://t") as c:
        assert (await c.get("/probe", headers=ANN)).status_code == 403
        assert (await c.get("/probe", headers=ADMIN)).status_code == 200


def test_closed_routes_declare_security_in_openapi() -> None:
    paths = app.openapi()["paths"]
    assert "security" in paths["/api/v1/admin/decks/{deck_id}"]["delete"]
    assert "security" in paths["/api/v1/decks"]["get"]
    assert "security" not in paths["/api/v1/auth/token"]["post"]
