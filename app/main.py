import asyncio
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

WAIT = 0.2  # однакове очікування для /sync і /async

app = FastAPI(title="Flashcards: User, Deck, Card, StudyAttempt")


@app.middleware("http")
async def process_time(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/sync")
async def slow_sync() -> dict[str, float]:
    time.sleep(WAIT)  # навмисно блокує цикл подій: async def не йде в пул потоків
    return {"waited": WAIT}


@app.get("/async")
async def slow_async() -> dict[str, float]:
    await asyncio.sleep(WAIT)
    return {"waited": WAIT}
