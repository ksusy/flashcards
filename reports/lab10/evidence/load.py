# навантаження на api :8080 для панелі Grafana: 6 клієнтів, сценарій навчання й трохи 404
import asyncio
import random
import sys
import time

import httpx

B = "http://localhost:8080/api/v1"
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 180


async def user(n: int) -> None:
    email = f"load{n}-{int(time.time())}@example.com"
    async with httpx.AsyncClient(timeout=10) as c:
        await c.post(f"{B}/auth/register", json={"email": email, "password": "load-pass-123456"})
        tok = (
            await c.post(
                f"{B}/auth/token", data={"username": email, "password": "load-pass-123456"}
            )
        ).json()
        c.headers["Authorization"] = f"Bearer {tok['access_token']}"
        deck = (await c.post(f"{B}/decks", json={"title": f"Load {n}"})).json()["id"]
        cards = [
            (await c.post(f"{B}/decks/{deck}/cards", json={"front": f"q{i}", "back": "a"})).json()[
                "id"
            ]
            for i in range(10)
        ]
        end = time.monotonic() + SECONDS
        while time.monotonic() < end:
            roll = random.random()
            if roll < 0.35:
                await c.get(f"{B}/decks")
            elif roll < 0.6:
                await c.get(f"{B}/cards/{random.choice(cards)}")
            elif roll < 0.85:
                body = {
                    "card_id": random.choice(cards),
                    "correct": random.random() < 0.7,
                    "response_ms": random.randint(500, 9000),
                }
                await c.post(f"{B}/attempts", json=body)
            elif roll < 0.95:
                await c.get(f"{B}/stats")
            else:
                await c.get(f"{B}/decks/{random.randint(10**6, 10**7)}")  # чужа чи відсутня — 404
            await asyncio.sleep(random.uniform(0.02, 0.1))


async def main() -> None:
    await asyncio.gather(*(user(n) for n in range(6)))


asyncio.run(main())
