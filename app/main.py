import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.api import admin, cards, decks, system
from app.core.config import Settings
from app.repositories.memory import seeded_store

log = logging.getLogger("uvicorn.error")
settings = Settings()  # падає на старті, якщо бракує обов'язкової змінної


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
    log.info("lifespan: start")
    app.state.store = seeded_store()
    task = asyncio.create_task(watchdog(0.1))
    yield
    task.cancel()
    log.info("lifespan: stop")


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(system.router)
for module in (decks, cards, admin):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def process_time(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response
