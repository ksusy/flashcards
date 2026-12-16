import asyncio
import hashlib
import time

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.api.deps import require_role
from app.core.db import ping
from app.core.errors import Unavailable
from app.models import Role

# службові маршрути поза контрактом: проби живості й вимірювання ЛР1 (main ховає їх з документа)
router = APIRouter(tags=["system"])
# /sync і /hash палять 0.2 с на запит: приховати з документа не захист, тому лише для admin
lab1 = APIRouter(tags=["system"], dependencies=[Depends(require_role(Role.admin))])

WAIT = 0.2  # однакове очікування для /sync і /async
HASH_ITERATIONS = 260_000  # підібрано під ~0.2 с на машині вимірювання


class Health(BaseModel):
    status: str


class Waited(BaseModel):
    waited: float


class Digest(BaseModel):
    digest: str


class Ready(BaseModel):
    status: str
    db: str


@router.get("/health")
async def health() -> Health:
    # лише процес: канарка ЛР1 не має залежати від бази
    return Health(status="ok")


@router.get("/healthz", responses={503: {"description": "база недоступна"}})
async def healthz() -> Ready:
    if not await ping():
        raise Unavailable("немає з'єднання з базою даних")
    return Ready(status="ok", db="ok")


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
