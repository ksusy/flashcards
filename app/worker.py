# робітник черги — окремий процес: uv run dramatiq app.worker --processes 1 --threads 2
import asyncio
import time
import uuid

import dramatiq
import structlog
from dramatiq.brokers.redis import RedisBroker
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.clients.generator import get_generator
from app.core.config import settings
from app.core.logs import configure_logging
from app.services.jobs import MAX_ATTEMPTS, run_job

configure_logging(settings.log_level)  # робітник пише такі самі рядки JSON, як і API
log = structlog.get_logger()
dramatiq.set_broker(RedisBroker(url=settings.redis_url))  # type: ignore[no-untyped-call]


# щонайменше одна доставка: задача мусить витримувати повторний запуск (див. run_job)
@dramatiq.actor(max_retries=MAX_ATTEMPTS, min_backoff=1_000, max_backoff=30_000)
def generate_cards(job_id: str) -> None:
    asyncio.run(work(uuid.UUID(job_id)))


async def work(job_id: uuid.UUID) -> str:
    # власний рушій на запуск: asyncio.run щоразу створює новий цикл подій
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    start = time.perf_counter()
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        state = await run_job(sessions, job_id, get_generator())
    finally:
        await engine.dispose()
    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    log.info("job_finished", job_id=str(job_id), state=state, duration_ms=duration_ms)
    return state


def enqueue(job_id: uuid.UUID) -> None:
    generate_cards.send(str(job_id))
