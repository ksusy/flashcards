# робітник черги — окремий процес: uv run dramatiq app.worker --processes 1 --threads 2
import asyncio
import uuid

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.clients.generator import get_generator
from app.core.config import settings
from app.services.jobs import MAX_ATTEMPTS, run_job

dramatiq.set_broker(RedisBroker(url=settings.redis_url))  # type: ignore[no-untyped-call]


# щонайменше одна доставка: задача мусить витримувати повторний запуск (див. run_job)
@dramatiq.actor(max_retries=MAX_ATTEMPTS, min_backoff=1_000, max_backoff=30_000)
def generate_cards(job_id: str) -> None:
    asyncio.run(work(uuid.UUID(job_id)))


async def work(job_id: uuid.UUID) -> str:
    # власний рушій на запуск: asyncio.run щоразу створює новий цикл подій
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        return await run_job(sessions, job_id, get_generator())
    finally:
        await engine.dispose()


def enqueue(job_id: uuid.UUID) -> None:
    generate_cards.send(str(job_id))
