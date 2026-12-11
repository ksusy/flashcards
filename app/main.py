import asyncio
import hashlib
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

WAIT = 0.2  # однакове очікування для /sync і /async
HASH_ITERATIONS = 260_000  # підібрано під ~0.2 с на машині вимірювання

log = logging.getLogger("uvicorn.error")


async def watchdog(threshold: float, interval: float = 0.05) -> None:
    # прокидаємося кожні interval с; запізнення означає, що цикл подій був заблокований
    loop = asyncio.get_running_loop()
    while True:
        start = loop.time()
        await asyncio.sleep(interval)
        lag = loop.time() - start - interval
        if lag > threshold:
            log.warning("event loop blocked for %.0f ms", lag * 1000)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(watchdog(0.1))
    yield
    task.cancel()


app = FastAPI(title="Flashcards: User, Deck, Card, StudyAttempt", lifespan=lifespan)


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


def _hash(text: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", text.encode(), b"lab01", HASH_ITERATIONS).hex()


@app.get("/hash")
async def make_hash(text: str, response: Response) -> dict[str, str]:
    wall0, cpu0 = time.perf_counter(), time.process_time()
    digest = _hash(text)
    wall = time.perf_counter() - wall0
    cpu = time.process_time() - cpu0
    response.headers["X-CPU-Share"] = f"{cpu / wall:.2f}"
    return {"digest": digest}


@app.get("/hash-thread")
async def make_hash_thread(text: str) -> dict[str, str]:
    # те саме обчислення в окремому потоці: цикл подій лишається вільним
    return {"digest": await asyncio.to_thread(_hash, text)}
