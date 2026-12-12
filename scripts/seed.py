# наповнення бази для вимірювань ЛР4; запуск: make seed (або uv run python -m scripts.seed)
import asyncio

from sqlalchemy import text

from app.core.db import engine

DECKS = {2: 100, 3: 20}  # власник -> кількість колод; ann (2) — користувач вимірювань
CARDS_PER_DECK = 30
ATTEMPTS_PER_CARD = 10

# повторний запуск прибирає лише свої рядки (картки й спроби — каскадом)
CLEAN = "delete from decks where title like 'Seed %'"
DECK = """insert into decks (owner_id, title, daily_goal, new_per_day, created_at)
select :owner, 'Seed ' || n, 20, 10, now() - n * interval '1 hour'
from generate_series(1, :n) n"""
CARD = """insert into cards (deck_id, front, back)
select d.id, 'word ' || n, 'слово ' || n
from decks d cross join generate_series(1, :n) n where d.title like 'Seed %'"""
ATTEMPT = """insert into attempts (user_id, card_id, correct, response_ms, answered_at)
select d.owner_id, c.id, random() < 0.7, (500 + random() * 5000)::int,
       now() - random() * interval '30 days'
from cards c join decks d on d.id = c.deck_id cross join generate_series(1, :n)
where d.title like 'Seed %'"""
# лічильник вільних місць узгоджений з кількістю карток
SLOTS = """update decks set card_slots = 500 - (select count(*) from cards where deck_id = decks.id)
where title like 'Seed %'"""
COUNTS = """select (select count(*) from decks), (select count(*) from cards),
       (select count(*) from attempts)"""


async def main() -> None:
    async with engine.begin() as conn:
        await conn.execute(text(CLEAN))
        for owner, n in DECKS.items():
            await conn.execute(text(DECK), {"owner": owner, "n": n})
        await conn.execute(text(CARD), {"n": CARDS_PER_DECK})
        await conn.execute(text(ATTEMPT), {"n": ATTEMPTS_PER_CARD})
        await conn.execute(text(SLOTS))
        await conn.execute(text("analyze"))  # свіжа статистика для планувальника
        decks, cards, attempts = (await conn.execute(text(COUNTS))).one()
    await engine.dispose()
    print(f"decks={decks} cards={cards} attempts={attempts}")


if __name__ == "__main__":
    asyncio.run(main())
