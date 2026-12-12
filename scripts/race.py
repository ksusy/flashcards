# гонка на decks.card_slots: дві паралельні POST /decks/{id}/cards на останнє місце
# запуск (сервер на :8000): uv run python -m scripts.race [спроб]
import asyncio
import sys

import httpx
from sqlalchemy import text

from app.core.db import engine

API = "http://localhost:8000/api/v1"
ANN = {"X-User-Id": "2"}


async def last_slot(c: httpx.AsyncClient, n: int) -> int:
    deck = (await c.post("/decks", json={"title": f"Race {n}"}, headers=ANN)).json()
    async with engine.begin() as conn:  # підготовка: лишаємо одне вільне місце
        await conn.execute(text("update decks set card_slots = 1 where id = :id"), deck)
    return int(deck["id"])


async def trial(c: httpx.AsyncClient, n: int) -> str:
    deck_id = await last_slot(c, n)
    url = f"/decks/{deck_id}/cards"
    posts = [c.post(url, json={"front": f"q{i}", "back": "a"}, headers=ANN) for i in (1, 2)]
    codes = sorted(r.status_code for r in await asyncio.gather(*posts))
    deck = (await c.get(f"/decks/{deck_id}", headers=ANN)).json()
    cards = (await c.get(f"{url}", headers=ANN)).json()["total"]
    await c.delete(f"/decks/{deck_id}", headers=ANN)
    return f"коди {codes}, карток {cards}, card_slots {deck['card_slots']}"


async def main(trials: int) -> None:
    async with httpx.AsyncClient(base_url=API) as c:
        await c.delete("/decks/0", headers=ANN)  # прогрів з'єднання
        results = [await trial(c, n) for n in range(trials)]
    await engine.dispose()
    for line in sorted(set(results)):
        print(f"{results.count(line):3} × {line}")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
