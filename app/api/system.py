import asyncio
import hashlib
import secrets
import time
from collections.abc import Awaitable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel
from redis.exceptions import RedisError

from app.api.deps import require_role
from app.core.config import settings
from app.core.db import ping
from app.core.errors import NotFound, Unavailable
from app.models import Role
from app.repositories.cache import redis

# службові маршрути поза контрактом: проби живості й вимірювання ЛР1 (main ховає їх з документа)
router = APIRouter(tags=["system"])
# /sync і /hash палять 0.2 с на запит: приховати з документа не захист, тому лише для admin
lab1 = APIRouter(tags=["system"], dependencies=[Depends(require_role(Role.admin))])

WAIT = 0.2  # однакове очікування для /sync і /async
HASH_ITERATIONS = 260_000  # підібрано під ~0.2 с на машині вимірювання


class Health(BaseModel):
    status: str


class Ready(Health):
    checks: dict[str, str]


class Waited(BaseModel):
    waited: float


class Digest(BaseModel):
    digest: str


@router.get("/health")
async def health() -> Health:
    # лише процес: канарка ЛР1 не має залежати від бази
    return Health(status="ok")


@router.get("/livez")
async def livez() -> Health:
    # жодного зовнішнього виклику: перезапуск контейнера базі не допоможе, а прогрітий пул згубить
    return Health(status="ok")


CHECKS_TTL = 3.0  # балансувальник питає часто: база не мусить отримувати пінг на кожну пробу
_checks: tuple[float, dict[str, str]] = (0.0, {})


async def probe(check: Awaitable[object]) -> str:
    # межа 1 с: база, що приймає з'єднання й мовчить, не повісить /readyz на 30 с
    try:
        await asyncio.wait_for(check, 1.0)
        return "ok"
    except (TimeoutError, OSError, RedisError):
        return "down"


async def dependency_checks() -> dict[str, str]:
    global _checks
    if time.monotonic() - _checks[0] > CHECKS_TTL:
        # паралельно: обидві межі по 1 с не складаються
        db_ok, redis_state = await asyncio.gather(ping(), probe(redis.ping()))
        _checks = (time.monotonic(), {"db": "ok" if db_ok else "down", "redis": redis_state})
    return _checks[1]


@router.get(
    "/readyz", responses={503: {"description": "не готовий: старт, зупинка або залежність"}}
)
async def readyz(request: Request) -> Ready:
    # прапорець першим: під час прогріву й зупинки трафік не потрібен, хоч база й жива
    if not getattr(request.app.state, "ready", False):
        raise Unavailable("сервіс стартує або зупиняється", checks={"app": "not_ready"})
    checks = await dependency_checks()
    if "down" in checks.values():
        raise Unavailable("залежність не відповідає", checks=checks)
    return Ready(status="ok", checks=checks)


async def metrics_allowed(authorization: Annotated[str, Header()] = "") -> None:
    # /metrics — для збирача, не для світу: без токена маршруту ніби немає
    token = settings.metrics_token.get_secret_value()
    if not token or not secrets.compare_digest(authorization, f"Bearer {token}"):
        raise NotFound("маршруту немає")


@router.get("/metrics", dependencies=[Depends(metrics_allowed)])
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@lab1.get("/sync")
async def slow_sync() -> Waited:
    time.sleep(WAIT)  # навмисно блокує цикл подій: async def не йде в пул потоків
    return Waited(waited=WAIT)


@lab1.get("/async")
async def slow_async() -> Waited:
    await asyncio.sleep(WAIT)
    return Waited(waited=WAIT)


def _hash(text: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", text.encode(), b"lab01", HASH_ITERATIONS).hex()


@lab1.get("/hash")
async def make_hash(text: str, response: Response) -> Digest:
    wall0, cpu0 = time.perf_counter(), time.thread_time()
    digest = _hash(text)
    wall = time.perf_counter() - wall0
    cpu = time.thread_time() - cpu0
    response.headers["X-CPU-Share"] = f"{cpu / wall:.2f}"
    return Digest(digest=digest)


@lab1.get("/hash-thread")
async def make_hash_thread(text: str) -> Digest:
    # те саме обчислення в окремому потоці: цикл подій лишається вільним
    return Digest(digest=await asyncio.to_thread(_hash, text))
