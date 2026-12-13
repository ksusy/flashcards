import asyncio
import logging
import re
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import admin, attempts, auth, cards, decks, system
from app.core.config import settings
from app.core.db import engine
from app.core.errors import AppError
from app.core.logs import request_id as request_id_var
from app.errors import app_error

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


# чужий ідентифікатор приймаємо лише безпечного вигляду: без переводу рядка в журнал
SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


@app.middleware("http")
async def process_time(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{(time.perf_counter() - start) * 1000:.1f}"
    return response


@app.middleware("http")
async def request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # присланий X-Request-ID зберігаємо: той самий рядок знаходиться в журналах усіх сервісів
    sent = request.headers.get("X-Request-ID", "")
    rid = sent if SAFE_ID.fullmatch(sent) else secrets.token_hex(6)
    request.state.request_id = rid
    request_id_var.set(rid)
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(AppError)
async def on_app_error(request: Request, exc: AppError) -> JSONResponse:
    # усі види помилок каталогу: маршрути кидають виняток і не знають формату відповіді
    return app_error(request, exc)


@app.exception_handler(RequestValidationError)
async def on_invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    # пароль не повертається в тілі 422, а з ним — у журнали клієнтів і проксі
    errors = [{**e, "input": "***"} if "password" in e["loc"] else e for e in exc.errors()]
    return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)
