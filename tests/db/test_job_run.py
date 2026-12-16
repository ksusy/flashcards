import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy import text as text_
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.services import jobs
from app.services.jobs import MAX_ATTEMPTS, run_job
from tests.conftest import IDS

Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def job(engine: AsyncEngine) -> AsyncIterator[tuple[Sessions, uuid.UUID]]:
    # робітник комітить сам: справжні транзакції, колода прибирається після тесту
    job_id = uuid.uuid4()
    async with engine.begin() as conn:
        deck_id = await conn.scalar(
            text(
                "insert into decks (owner_id, title, daily_goal, new_per_day)"
                " values (:o, 'job', 20, 10) returning id"
            ),
            {"o": IDS["ann@example.com"]},
        )
        await conn.execute(
            text("insert into jobs (id, user_id, deck_id, payload) values (:i, :u, :d, :p)"),
            {
                "i": job_id,
                "u": IDS["ann@example.com"],
                "d": deck_id,
                "p": '{"text": "correr — бігти\\ncomer — їсти"}',
            },
        )
    yield async_sessionmaker(engine, expire_on_commit=False), job_id
    async with engine.begin() as conn:
        await conn.execute(text("delete from decks where id = :d"), {"d": deck_id})


async def state(sessions: Sessions, job_id: uuid.UUID) -> tuple[str, int, int]:
    async with sessions() as s:
        row = (
            await s.execute(
                text(
                    "select j.state, j.attempts,"
                    " (select count(*) from cards c where c.deck_id = j.deck_id)"
                    " from jobs j where j.id = :i"
                ),
                {"i": job_id},
            )
        ).one()
    return row[0], row[1], row[2]


async def test_rerun_of_done_job_creates_nothing(job: tuple[Sessions, uuid.UUID]) -> None:
    sessions, job_id = job
    assert await run_job(sessions, job_id) == "done"
    # повторна доставка того самого повідомлення: перша дія — перевірка стану, вихід
    assert await run_job(sessions, job_id) == "skipped"
    assert await state(sessions, job_id) == ("done", 1, 2)


def test_parse_cards_takes_only_question_answer_lines() -> None:
    text = "correr — бігти\nпросто рядок\ncomer: їсти\n — без питання"
    assert jobs.parse_cards(text, 50) == [("correr", "бігти"), ("comer", "їсти")]
    assert jobs.parse_cards(text, 1) == [("correr", "бігти")]


async def test_bad_material_fails_with_text(
    job: tuple[Sessions, uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions, job_id = job
    monkeypatch.setattr(jobs, "parse_cards", lambda text, limit: [])
    assert await run_job(sessions, job_id) == "failed"
    assert (await state(sessions, job_id))[0] == "failed"


async def test_transient_error_retries_then_fails(
    job: tuple[Sessions, uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions, job_id = job

    async def db_down(*args: object) -> str:
        raise ConnectionError("база недоступна")

    monkeypatch.setattr(jobs, "save_cards", db_down)
    for _ in range(MAX_ATTEMPTS - 1):
        with pytest.raises(ConnectionError):  # брокер повторить повідомлення
            await run_job(sessions, job_id)
    assert await run_job(sessions, job_id) == "failed"
    assert await state(sessions, job_id) == ("failed", MAX_ATTEMPTS, 0)


async def test_deck_deleted_during_generation(
    job: tuple[Sessions, uuid.UUID], engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions, job_id = job
    real_start = jobs.start

    async def start_then_delete_deck(s: Sessions, i: uuid.UUID) -> object:
        # власник видаляє колоду, поки задача виконується
        started = await real_start(s, i)
        async with engine.begin() as conn:
            await conn.execute(text_("delete from decks where title = 'job'"))
        return started

    monkeypatch.setattr(jobs, "start", start_then_delete_deck)
    assert await run_job(sessions, job_id) == "missing"
