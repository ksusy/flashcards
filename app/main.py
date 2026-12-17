import asyncio
import re
import secrets
import signal
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from http import HTTPStatus
from types import FrameType
from typing import Any

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import make_url
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import admin, attempts, auth, cards, decks, decks_v2, jobs, system
from app.core import metrics
from app.core.config import settings
from app.core.db import DB_DOWN, engine, ping, sql_count
from app.core.errors import (
    AppError,
    Forbidden,
    MethodNotAllowed,
    NotFound,
    Unauthorized,
    Unavailable,
)
from app.core.logs import configure_logging
from app.core.logs import request_id as request_id_var
from app.core.metrics import POOL_IN_USE
from app.docs import API_VERSION, DESCRIPTION, SERVERS, TAGS
from app.errors import PROBLEM_CONTENT, Problem, app_error, case_id, problem

configure_logging(settings.log_level)  # до першого запису: усе піде рядками JSON
log = structlog.get_logger()
POOL_IN_USE.set_function(lambda: engine.sync_engine.pool.checkedout())  # type: ignore[attr-defined]


async def watchdog(threshold: float, interval: float = 0.05) -> None:
    # прокидаємося кожні interval с; запізнення означає, що цикл подій був заблокований
    loop = asyncio.get_running_loop()
    while True:
        start = loop.time()
        await asyncio.sleep(interval)
        lag = loop.time() - start - interval
        if lag > threshold:
            log.warning("event_loop_blocked", lag_ms=round(lag * 1000))


def unready_on_sigterm(app: FastAPI) -> None:
    # uvicorn закриває сокет ще до зупинки lifespan: готовність знімаємо вже на сигнал
    if threading.current_thread() is not threading.main_thread():
        return  # TestClient крутить lifespan в іншому потоці, де сигнали недоступні
    prev = signal.getsignal(signal.SIGTERM)

    def handler(sig: int, frame: FrameType | None) -> None:
        app.state.ready = False
        if callable(prev):
            prev(sig, frame)

    signal.signal(signal.SIGTERM, handler)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    url = make_url(settings.database_url).render_as_string(hide_password=True)
    log.info("app_start", version=API_VERSION, database=url)
    app.state.ready = False
    task = asyncio.create_task(watchdog(0.1))
    # прогрів пулу до готовності: інакше перші запити після розгортання чекають на з'єднання
    log.info("pool_warmed", db_ok=await ping())
    app.state.ready = True
    unready_on_sigterm(app)
    yield
    # хвіст запитів уже дотягнувся в lame duck uvicorn (Dockerfile); лишилось закрити пул
    app.state.ready = False
    task.cancel()
    await engine.dispose()
    log.info("app_stop")


def operation_id(route: APIRoute) -> str:
    # правило заморожене з першою генерацією клієнта: decks_v2_create, cards_list_all, auth_login
    tag = route.tags[0] if route.tags else "api"  # маршрут без тегу — лише тимчасовий
    return f"{tag}_{route.name}"


app = FastAPI(
    title=settings.app_name,
    version=API_VERSION,
    description=DESCRIPTION,
    openapi_tags=TAGS,
    servers=SERVERS,
    generate_unique_id_function=operation_id,
    lifespan=lifespan,
)
# проби живості й вимірювання ЛР1 — поза контрактом; закриття — залежністю, а не прихованням
app.include_router(system.router, include_in_schema=False)
app.include_router(system.lab1, include_in_schema=False)
for module in (auth, decks, cards, attempts, jobs, admin):
    app.include_router(module.router, prefix="/api/v1")
app.include_router(attempts.stats_router, prefix="/api/v1")
app.include_router(decks_v2.router, prefix="/api/v2")


BAD_BODY = {"description": "тіло не декодується як UTF-8", "content": PROBLEM_CONTENT}


def openapi() -> dict[str, Any]:
    # фреймворк описує 422 своєю схемою HTTPValidationError, а відповідаємо ми problem+json
    if app.openapi_schema is None:
        spec = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
            tags=app.openapi_tags,
            servers=app.servers,
        )
        for operations in spec["paths"].values():
            for operation in operations.values():
                if "422" in operation["responses"]:
                    operation["responses"]["422"]["content"] = PROBLEM_CONTENT
                if "requestBody" in operation:
                    # лише битий UTF-8 фреймворк відхиляє з 400; хибний JSON — це 422
                    operation["responses"].setdefault("400", BAD_BODY)
        schemas = spec["components"]["schemas"]
        schemas.pop("HTTPValidationError"), schemas.pop("ValidationError")
        schemas["Problem"] = Problem.model_json_schema()
        app.openapi_schema = spec
    return app.openapi_schema


app.openapi = openapi  # type: ignore[method-assign]


# чужий ідентифікатор приймаємо лише безпечного вигляду: без переводу рядка в журнал
SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


@app.middleware("http")
async def observe(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # присланий X-Request-ID зберігаємо: той самий рядок знаходиться в журналах усіх сервісів
    sent = request.headers.get("X-Request-ID", "")
    rid = sent if SAFE_ID.fullmatch(sent) else secrets.token_hex(6)
    request.state.request_id = rid
    token, counter, status = request_id_var.set(rid), [0], 500
    sql_count.set(counter)
    start = time.perf_counter()  # perf_counter не стрибає назад, на відміну від time.time
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        elapsed = time.perf_counter() - start
        route = metrics.route_template(request.scope)  # шаблон, а не сирий шлях
        metrics.observe(request.method, route, status, elapsed)
        log.info(
            "request_finished",
            method=request.method,
            route=route,
            status=status,
            duration_ms=round(elapsed * 1000, 1),
            sql_count=counter[0],
        )
        request_id_var.reset(token)  # без reset контекст переживає запит
    response.headers["X-Request-ID"] = rid
    response.headers["X-Process-Time"] = f"{elapsed * 1000:.1f}"
    response.headers["X-Elapsed-ms"] = response.headers["X-Process-Time"]  # назва з методички ЛР9
    response.headers["X-SQL-Count"] = str(counter[0])
    return response


@app.exception_handler(AppError)
async def on_app_error(request: Request, exc: AppError) -> JSONResponse:
    # усі види помилок каталогу: маршрути кидають виняток і не знають формату відповіді
    return app_error(request, exc)


def printable(value: Any) -> Any:
    # самотній сурогат у введенні не кодується в UTF-8: без цього сама відповідь 422 впала б
    if isinstance(value, str):
        return value.encode("utf-8", "backslashreplace").decode("utf-8")
    if isinstance(value, dict):
        return {printable(k): printable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [printable(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def on_invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    # пароль не повертається в тілі 422, а з ним — у журнали клієнтів і проксі
    errors = [{**e, "input": "***"} if "password" in e["loc"] else e for e in exc.errors()]
    return problem(
        request,
        422,
        type=f"{settings.errors_base_uri}/validation",
        title="Запит не пройшов перевірку",
        detail=f"хибних полів: {len(errors)}",
        # jsonable_encoder: у ctx бувають винятки, без нього хибне тіло дало б 500 замість 422
        errors=printable(jsonable_encoder(errors)),
    )


# коди, які кидає сам фреймворк (невідомий шлях, метод, відсутній токен), -> види каталогу
FRAMEWORK: dict[int, type[AppError]] = {
    401: Unauthorized,
    403: Forbidden,
    404: NotFound,
    405: MethodNotAllowed,
}


@app.exception_handler(StarletteHTTPException)
async def on_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    kind = FRAMEWORK.get(exc.status_code)
    if kind is None:
        title = HTTPStatus(exc.status_code).phrase
        headers = dict(exc.headers or {})
        return problem(request, exc.status_code, headers, title=title, detail=str(exc.detail))
    response = app_error(request, kind(str(exc.detail)))
    response.headers.update(exc.headers or {})  # Allow для 405, WWW-Authenticate для 401
    return response


@app.exception_handler(Exception)
async def on_crash(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, DB_DOWN):
        log.error("dependency_unavailable", request_id=case_id(request), error=repr(exc))
        return app_error(request, Unavailable("залежність сервісу недоступна, повторіть пізніше"))
    # порядок: id випадку -> повне трасування в журнал -> тіло без технічних подробиць
    cid = case_id(request)
    # request_id явно: observe уже відкотив контекст, коли сюди дійшов виняток
    log.error("unhandled_exception", request_id=cid, path=request.url.path, exc_info=exc)
    return app_error(request, AppError(f"Випадок {cid}"))
