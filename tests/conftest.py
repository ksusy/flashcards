from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_store
from app.main import app
from app.repositories.memory import Store, seeded_store

ANN = {"X-User-Id": "2"}
ADMIN = {"X-User-Id": "1"}
BOB = {"X-User-Id": "3"}


@pytest.fixture
def store() -> Store:
    return seeded_store()


@pytest.fixture
async def client(store: Store) -> AsyncIterator[AsyncClient]:
    # свіже сховище на кожен тест: підміна джерела даних без правки обробників
    app.dependency_overrides[get_store] = lambda: store
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
