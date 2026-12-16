# наповнення бази для вимірювань (ЛР4, ЛР9); запуск: make seed (або uv run python -m scripts.seed)
# розподіл навмисно нерівний: два активні користувачі з десятками тисяч спроб і сотні майже порожніх
import asyncio
import secrets

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.db import engine
from app.core.security import hash_password

LIGHT_USERS = 300
# пошта -> (колод, карток у колоді, спроб на картку)
HEAVY = {"seed-ann@example.com": (60, 50, 20), "seed-bob@example.com": (20, 50, 20)}
LIGHT = (2, 10, 5)

# повторний запуск прибирає лише seed-користувачів (колоди, картки й спроби — каскадом)
CLEAN = "delete from users where email like 'seed-%'"
USERS = """insert into users (email, pw_hash)
select 'seed-user-' || n || '@example.com', :pw_hash from generate_series(1, :n) n"""
USER = "insert into users (email, pw_hash) values (:email, :pw_hash) returning id"
DECKS = """insert into decks (owner_id, title, daily_goal, new_per_day, created_at)
select u.id, 'Seed ' || n, 20, 10, now() - random() * interval '3 years'
from users u cross join generate_series(1, :decks) n where u.email = any(:emails)"""
CARDS = """insert into cards (deck_id, front, back)
select d.id, 'word ' || n, 'слово ' || n
from decks d join users u on u.id = d.owner_id cross join generate_series(1, :cards) n
where u.email = any(:emails)"""
ATTEMPTS = """insert into attempts (user_id, card_id, correct, response_ms, answered_at)
select d.owner_id, c.id, random() < 0.7, (500 + random() * 5000)::int,
       now() - random() * interval '3 years'
from cards c join decks d on d.id = c.deck_id join users u on u.id = d.owner_id
cross join generate_series(1, :per_card) where u.email = any(:emails)"""
SLOTS = """update decks set card_slots = 500 - (select count(*) from cards where deck_id = decks.id)
where owner_id in (select id from users where email like 'seed-%')"""
COUNTS = """select (select count(*) from users), (select count(*) from decks),
       (select count(*) from cards), (select count(*) from attempts)"""
TOP = """select u.email, count(*) from attempts a join users u on u.id = a.user_id
group by u.email order by 2 desc limit 3"""


async def fill(conn: AsyncConnection, emails: list[str], shape: tuple[int, int, int]) -> None:
    decks, cards, per_card = shape
    run = conn.execute
    await run(text(DECKS), {"decks": decks, "emails": emails})
    await run(text(CARDS), {"cards": cards, "emails": emails})
    await run(text(ATTEMPTS), {"per_card": per_card, "emails": emails})


async def main() -> None:
    # пароль seed-користувачів новий на кожен запуск і лише на екрані: у репозиторії його немає
    password = secrets.token_urlsafe(12)
    pw_hash = await hash_password(password)
    async with engine.begin() as conn:
        await conn.execute(text(CLEAN))
        await conn.execute(text(USERS), {"pw_hash": pw_hash, "n": LIGHT_USERS})
        for email, shape in HEAVY.items():
            await conn.execute(text(USER), {"email": email, "pw_hash": pw_hash})
            await fill(conn, [email], shape)
        light = [f"seed-user-{n}@example.com" for n in range(1, LIGHT_USERS + 1)]
        await fill(conn, light, LIGHT)
        await conn.execute(text(SLOTS))
        await conn.execute(text("analyze"))  # свіжа статистика для планувальника
        users, decks, cards, attempts = (await conn.execute(text(COUNTS))).one()
        top = (await conn.execute(text(TOP))).all()
    await engine.dispose()
    print(f"users={users} decks={decks} cards={cards} attempts={attempts}")
    print("найактивніші:", ", ".join(f"{email}={n}" for email, n in top))
    print(f"вхід: {', '.join(HEAVY)}, пароль {password}")


if __name__ == "__main__":
    asyncio.run(main())
