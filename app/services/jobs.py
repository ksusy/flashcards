# генерація карток як довга операція: створення задачі (API) і виконання (робітник)
import re
import uuid

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import KeyReused, NoCardSlots
from app.models import Deck, Job
from app.repositories.card import CardRepo
from app.repositories.job import JobRepo
from app.services.card import ensure_active

MAX_ATTEMPTS = 3  # тимчасові збої бази; далі — failed з текстом
CARDS_PER_JOB = 50
SEPARATOR = re.compile(r"\s+[—–-]\s+|:\s+")


def parse_cards(text: str, limit: int) -> list[tuple[str, str]]:
    # рядок «питання — відповідь» (або «питання: відповідь») стає карткою, решта пропускається
    pairs = []
    for line in text.splitlines():
        parts = [p.strip() for p in SEPARATOR.split(line, maxsplit=1)]
        if len(parts) == 2 and all(parts):
            pairs.append((parts[0][:300], parts[1][:1000]))
    return pairs[:limit]


class JobService:
    def __init__(self, repo: JobRepo) -> None:
        self.repo = repo

    async def create(self, key: uuid.UUID, user_id: int, deck: Deck, text: str) -> tuple[Job, bool]:
        ensure_active(deck)
        payload = {"text": text}
        if job := await self.repo.add(key, user_id, deck.id, payload):
            return job, True
        # повтор: та сама задача віддається, а не створюється вдруге
        done = await self.repo.get(key, None)
        if done is None or (done.user_id, done.deck_id, done.payload) != (
            user_id,
            deck.id,
            payload,
        ):
            raise KeyReused("цей Idempotency-Key уже використано для іншої задачі")
        return done, False

    async def get(self, job_id: uuid.UUID, user_id: int | None) -> Job | None:
        return await self.repo.get(job_id, user_id)


async def finish(
    sessions: async_sessionmaker[AsyncSession], job_id: uuid.UUID, **fields: object
) -> str:
    async with sessions() as s, s.begin():
        job = await JobRepo(s).lock(job_id)
        if job is None:  # колоду видалено разом із задачею під час генерації
            return "missing"
        if job.state != "done":
            for name, value in {**fields, "finished_at": func.now()}.items():
                setattr(job, name, value)
        return job.state


async def start(sessions: async_sessionmaker[AsyncSession], job_id: uuid.UUID) -> Job | None:
    # перша дія — перевірка стану: повторна доставка завершеної задачі нічого не робить
    async with sessions() as s, s.begin():
        job = await JobRepo(s).lock(job_id)
        if job is None or job.state in ("done", "failed"):
            return None
        job.state, job.attempts = "running", job.attempts + 1
        return job


async def run_job(sessions: async_sessionmaker[AsyncSession], job_id: uuid.UUID) -> str:
    job = await start(sessions, job_id)
    if job is None:
        return "skipped"
    pairs = parse_cards(job.payload["text"], CARDS_PER_JOB)
    if not pairs:  # некоректний матеріал: повтор не допоможе
        error = "у матеріалі не знайдено пар «питання — відповідь»"
        return await finish(sessions, job_id, state="failed", error=error)
    try:
        return await save_cards(sessions, job, pairs)
    except Exception as exc:  # тимчасовий збій: брокер повторить, поки є спроби
        if job.attempts >= MAX_ATTEMPTS:
            error = f"{job.attempts} спроби: {exc!r}"[:500]
            return await finish(sessions, job_id, state="failed", error=error)
        raise


async def save_cards(
    sessions: async_sessionmaker[AsyncSession], job: Job, pairs: list[tuple[str, str]]
) -> str:
    # результат фіксується в базі разом із картками — одна транзакція, до будь-якої дії назовні
    try:
        async with sessions() as s, s.begin():
            # спершу рядок задачі: колода могла зникнути разом із задачею під час генерації
            if (locked := await JobRepo(s).lock(job.id)) is None:
                return "missing"
            cards = CardRepo(s)
            ids = await cards.add_many(job.deck_id, list(dict(pairs).items()))
            if ids and not await cards.take_slot(job.deck_id, len(ids)):
                raise NoCardSlots(f"у колоді немає {len(ids)} вільних місць")
            locked.state, locked.finished_at = "done", func.now()
            locked.result = {"created": len(ids), "card_ids": ids}
            return "done"
    except NoCardSlots as exc:
        return await finish(sessions, job.id, state="failed", error=exc.detail)
