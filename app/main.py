import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api import admin, attempts, auth, cards, decks, system
from app.core.config import settings
from app.core.db import engine
from app.services.errors import Conflict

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
    log.info("lifespan: start")
    task = asyncio.create_task(watchdog(0.1))
    yield
    task.cancel()
    await engine.dispose()  # закрити з'єднання пулу
    log.info("lifespan: stop")


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(system.router)
for module in (auth, decks, cards, attempts, admin):
    app.include_router(module.router, prefix="/api/v1")


@app.middleware("http")
async def process_time(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response


@app.exception_handler(Conflict)
async def on_conflict(request: Request, exc: Conflict) -> JSONResponse:
    # правило предметної області порушене поточним станом: 409 з будь-якого маршруту
    return JSONResponse({"detail": str(exc)}, status_code=409)


# порушене обмеження бази -> зрозуміла відмова; невідоме обмеження — помилка коду, лишається 500
CONFLICTS = {
    "uq_users_email": "акаунт з такою поштою вже є",
    "uq_decks_owner_title": "колода з такою назвою вже є",
    "ck_decks_new_within_goal": "new_per_day не може перевищувати daily_goal",
    "uq_cards_deck_front": "у колоді вже є картка з таким питанням",
}


@app.exception_handler(IntegrityError)
async def on_integrity(request: Request, exc: IntegrityError) -> JSONResponse:
    # asyncpg кладе ім'я обмеження у виняток-причину
    name = getattr(getattr(exc.orig, "__cause__", None), "constraint_name", None)
    if name not in CONFLICTS:
        raise exc
    return JSONResponse({"detail": CONFLICTS[name]}, status_code=409)


@app.exception_handler(RequestValidationError)
async def on_invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    # пароль не повертається в тілі 422, а з ним — у журнали клієнтів і проксі
    errors = [{**e, "input": "***"} if "password" in e["loc"] else e for e in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)
