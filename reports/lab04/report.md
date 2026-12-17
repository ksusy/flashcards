# Звіт до ЛР4. Моделі даних, міграції Alembic і межі транзакції

- Дисципліна: Технології серверного програмування та API
- Робота: лабораторна робота 4. Моделі даних, міграції Alembic і межі транзакції
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Репозиторій: https://github.com/ksusy/flashcards. Гілка: [lab-04](https://github.com/ksusy/flashcards/tree/lab-04). Зміни роботи:
  [lab-03...lab-04](https://github.com/ksusy/flashcards/compare/lab-03...lab-04).
- Запуск з чистого клону (потрібні uv, Docker, make): `uv sync`, потім `make run` — піднімає PostgreSQL у
  docker, накочує міграції (`alembic upgrade head`) і запускає сервіс на :8000. Перевірено з чистого клону
  ([evidence/clean_clone.txt](evidence/clean_clone.txt)): `/healthz` → `{"status":"ok","db":"ok"}`,
  `POST /api/v1/decks` → 201. Без make те саме: `docker compose up -d --wait db`, `uv run alembic upgrade head`,
  `uv run uvicorn app.main:app --port 8000`.
- Цілі Makefile: `make migrate` (upgrade head), `make reset` (downgrade base + upgrade head), `make seed`,
  `make run`, `make test`. Файли: [.env.example](../../.env.example), [docker-compose.yml](../../docker-compose.yml),
  [Makefile](../../Makefile).

## 0. Мета, умови й технології

**Мета.** Перевести сервіс на справжню базу даних так, щоб схему можна було відтворити однією командою:
моделі SQLAlchemy 2.x, ланцюг міграцій Alembic, шар доступу до даних і одна межа транзакції.

**Що було на вході й на виході.** На вході — маршрути з роздільними схемами Pydantic, фільтрами й
пагінацією над сховищем у пам'яті (ЛР3). На виході — застосунок зі станом: PostgreSQL у docker, чотири
таблиці, дві ланки міграцій, репозиторії, `get_session` як єдине місце транзакції, виміряні N+1 і гонка.

**Технології.** Python 3.12, FastAPI, SQLAlchemy 2.x (async, `asyncpg`), Alembic (`-t async`), PostgreSQL 17
у docker compose, pydantic-settings, uv, make, pytest + httpx, ruff, mypy, psql, curl, Swagger UI.

**Умови методички й де вони виконані.**

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1: служба PostgreSQL із томом, `.env.example`, рушій один на процес з `pool_size=10`, `max_overflow=5`, `pool_pre_ping` | так | розд. 3; [live_schema.txt](evidence/live_schema.txt) |
| Крок 1: `select 1` у psql і `/healthz` 200 про з'єднання | так | розд. 3; скріншоти `db_up`, `live_schema` |
| Крок 2: `app/models/`, `\| None` лише зі змістом, іменовані CheckConstraint і складений індекс, `back_populates`, `lazy="raise"` | так | розд. 4 |
| Крок 2: `mypy app/` чистий, у метаданих таблиці множиною (методичка: три; у мене чотири, бо `users` теж таблиця) | так, з відхиленням у кількості | розд. 4; `lint.txt` |
| Крок 3: `expire_on_commit=False`, `get_session` з вкладеними менеджерами, жодного `commit()` в обробниках | так | розд. 3; `grep_api.txt` |
| Крок 3: 409 після `add()` не лишає рядка (тест + живий запит) | так | розд. 3; `live_rollback.txt` |
| Крок 4: `alembic init -t async`, `target_metadata`, URL із налаштувань, імпорт усіх моделей; чернетка без `drop_table` у `upgrade()` | так | розд. 5; `migration1_draft.py.txt` |
| Крок 4: `alembic current` = `alembic heads`, голова одна | так | розд. 5; `live_schema.txt` |
| Крок 5: чиста база: upgrade, downgrade base, upgrade, `\dt`; цілі `make migrate` і `make reset` | так | розд. 5; `clean_db.txt`, `make.txt` |
| Крок 6: друга міграція на базі з рядками: nullable, `op.execute`, NOT NULL; індекс; EXPLAIN ANALYZE до й після | так | розд. 6, 7; `live_explain.txt` |
| Крок 7: `app/repositories/`, у `app/api/` немає `select(`; тест репозиторію без TestClient; `--durations` | так, з застереженням: різниця в часі менша, ніж у методичці | розд. 11 |
| Крок 8: `scripts/seed.py` ≥ 2000 рядків; N+1: лог до й після, `selectinload` або `func.count`; тест на кількість запитів | так (36 000 спроб; агрегат `count`) | розд. 8; `n_plus_one.txt` |
| Крок 8: гонка: без блокування обидва успішні, після виправлення 201 і 409, CHECK не спрацював | так | розд. 9; `live_race.txt` |
| Індивідуальне завдання: три сутності, JSONB-колонка, фільтри лише по колонках | так, з відхиленням: дати завершення в спроби немає, її роль виконує `decks.archived_at` | розд. 1, 4 |
| Індивідуальне завдання: ≥ 2 міграції, друга додає обов'язкову колонку до таблиці з рядками | так | розд. 6 |
| Типові помилки: `create_all` і `upgrade` у lifespan не використано | так | розд. 3, 5 (схема лише через Alembic) |
| Вимоги до звіту: гілка, окремі коміти, `.env.example`, `docker-compose.yml`, `make migrate`, `make reset` | так | шапка, розд. 2 |
| Вимоги до звіту: лістинги моделей, речення на кожну необов'язкову колонку | так | розд. 4 |
| Вимоги до звіту: протокол чистої бази (upgrade, heads, `\dt`) | так | розд. 5 |
| Вимоги до звіту: друга міграція й пояснення порядку трьох кроків | так | розд. 6 |
| Вимоги до звіту: N+1 до й після з кількістю запитів, часом і обґрунтуванням стратегії | так | розд. 8 |
| Вимоги до звіту: EXPLAIN ANALYZE до й після з часом | так | розд. 7 |
| Вимоги до звіту: опис експерименту з гонкою | так | розд. 9 |

**Питання вхідного контролю** (короткі відповіді; повніше — `reports/lab04-explain.md`):

1. `Mapped[str]` — `VARCHAR NOT NULL`, `Mapped[str | None]` — `VARCHAR NULL`; обов'язковість задає наявність `| None` в анотації.
2. `flush()` надсилає SQL у відкриту транзакцію, `commit()` її фіксує. Відразу після `add(obj)` `obj.id` — `None`.
3. З'єднань не більше 10 (плюс `max_overflow`); сесій можна створити скільки завгодно: сесія бере з'єднання лише на час запиту.
4. Після `commit()` без цього параметра атрибути протерміновані, а їх читання під час серіалізації дає лінивий запит поза async-контекстом: `MissingGreenlet`.
5. `alembic upgrade head` накочує всі ланки до голови; номер поточної ланки лежить у таблиці `alembic_version`.
6. Перейменування колонки (autogenerate робить drop + add, дані зникають; правити на `alter_column(new_column_name=...)`) і нова NOT NULL колонка в таблиці з рядками (додати nullable, заповнити `op.execute`, посилити). Ще: зміна типу без `USING`.
7. `lazy="select"`: 1 + 50 = 51 запит; `selectinload`: 2.

## 1. Відображення індивідуального завдання

Предметна область власна (затверджена в ЛР1), тому три сутності завдання відображено так:

| Завдання | У сервісі | Чим виконано вимогу |
|---|---|---|
| каталожна позиція з лічильником | колода `decks` | `card_slots` — скільки карток ще можна додати (ліміт 500); `CHECK card_slots >= 0` |
| особа | користувач `users` | власник колод і автор спроб |
| подія з датою та необов'язковою датою завершення | спроба `attempts` (подія); дату завершення — див. відхилення нижче | `answered_at` — дата події; необов'язкова дата завершення — `decks.archived_at` (NULL — колода активна) |
| колонка JSONB | `decks.settings` | довільні налаштування клієнта, фільтрів по них немає |

**Свідоме відхилення від завдання.** У методичці подія видачі-повернення має дві дати: видачі й
необов'язкову дату завершення. Спроба відповіді на картку миттєва: вона не відкривається й не закривається,
тож дати завершення в неї немає за змістом. Додавати до `attempts` колонку, яка завжди `NULL`, означало б
модель без змісту. Тому дві дати рознесено так: `attempts.answered_at` — дата події, а необов'язкову дату
завершення з тим самим змістом «`NULL` — ще не завершено» має колода (`decks.archived_at`). Типова помилка
методички (дата завершення без `| None`) тут перевіряється саме на `archived_at`.

Фільтри API (з ЛР3) і колонки, на які вони лягають: `q` → `decks.title`, `archived` → `decks.archived_at`,
`created_after` → `decks.created_at`, `deck_id` → `cards.deck_id`, `card_id` і `correct` → однойменні колонки
`attempts`. Жоден фільтр не читає ключ усередині JSONB.

## 2. Коміти гілки

Окремі коміти на моделі, міграції й шар доступу до даних (дати — за розкладом роботи):

| Коміт | Що |
|---|---|
| [`84d813d`](https://github.com/ksusy/flashcards/commit/84d813d) | чекліст, залежності SQLAlchemy, asyncpg, Alembic |
| [`4fba23e`](https://github.com/ksusy/flashcards/commit/4fba23e) | PostgreSQL у docker-compose, `DATABASE_URL` у Settings, рушій, `get_session`, `/healthz`, Makefile |
| [`dac39cb`](https://github.com/ksusy/flashcards/commit/dac39cb) | **моделі** SQLAlchemy з іменованими обмеженнями й `lazy="raise"` |
| [`b5389ce`](https://github.com/ksusy/flashcards/commit/b5389ce) | **перша міграція** (Alembic async) |
| [`7b111cc`](https://github.com/ksusy/flashcards/commit/7b111cc) | **шар доступу до даних**: репозиторії й сервіси на сесії, транзакція в `get_session`, тести на PostgreSQL |
| [`6f51ab9`](https://github.com/ksusy/flashcards/commit/6f51ab9) | `scripts/seed.py` |
| [`63dcc8c`](https://github.com/ksusy/flashcards/commit/63dcc8c) | **друга міграція**: `card_slots` у три кроки, CHECK, індекс; EXPLAIN до/після |
| [`370751a`](https://github.com/ksusy/flashcards/commit/370751a) | N+1: агрегат замість запиту на колоду, тест на кількість запитів |
| [`9dae27e`](https://github.com/ksusy/flashcards/commit/9dae27e) | лічильник `card_slots` у наївному вигляді й експеримент гонки (стан «до») |
| [`114230d`](https://github.com/ksusy/flashcards/commit/114230d) | гонка: атомарний UPDATE з умовою, тест двох паралельних сесій |
| [`147fbcb`](https://github.com/ksusy/flashcards/commit/147fbcb) | відтворення на чистому контейнері, `make migrate/reset/seed`, README |
| [`77fea6f`](https://github.com/ksusy/flashcards/commit/77fea6f) | виправлення за рев'ю (див. розділ 10) |
| [`c3abc50`](https://github.com/ksusy/flashcards/commit/c3abc50) | злиття виправлень ЛР3 (204 без `Content-Type`, тести чужих об'єктів і сторінок) |
| [`485afc2`](https://github.com/ksusy/flashcards/commit/485afc2) | тест відкоту перевіряє й `card_slots`; 409 на вичерпаний ліміт у контракті |
| [`13bc8ef`](https://github.com/ksusy/flashcards/commit/13bc8ef) | свіжі докази: чиста база, чистий клон, EXPLAIN `count(*)`, grep, ruff/mypy, pytest |

## 3. Підключення бази й межа транзакції

[app/core/db.py](../../app/core/db.py) — рушій і фабрика одні на процес, сесія — одна на запит:

```python
import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# рушій і фабрика — одні на процес; сесія — одна на запит
engine = create_async_engine(
    settings.database_url, echo=settings.db_echo, pool_size=10, max_overflow=5, pool_pre_ping=True
)
# без expire_on_commit=False серіалізація після COMMIT дає MissingGreenlet
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    # єдина межа транзакції: без винятку — COMMIT, з винятком — ROLLBACK, потім close()
    async with SessionFactory() as session, session.begin():
        yield session


# scope="function": COMMIT до відправлення відповіді, інакше збій коміту клієнт не побачить
Session = Annotated[AsyncSession, Depends(get_session, scope="function")]


async def ping() -> bool:
    try:
        async with asyncio.timeout(2), engine.connect() as conn:
            await conn.execute(text("select 1"))
        return True
    except (OSError, SQLAlchemyError):
        return False
```

- В `app/api/` немає жодного `select(` чи `commit()` (`grep -rn "select(\|commit()" app/api/` нічого не знаходить,
  [evidence/grep_api.txt](evidence/grep_api.txt)):
  обробники отримують сервіс, сервіс — репозиторій, репозиторій — сесію.
- **`scope="function"`** — рішення, якого немає в методичці. У FastAPI 0.168 код після `yield` у залежності
  за замовчуванням (`scope="request"`) виконується **після** відправлення відповіді. Тоді COMMIT ішов би вже
  після того, як клієнт отримав 201, і збій коміту клієнт не побачив би. З `scope="function"` COMMIT
  виконується до відповіді.
- Репозиторії роблять `flush()` одразу після `add()`: `id` потрібен для `Location`, а порушення унікальності
  має впасти всередині обробника. Обробник `IntegrityError` у [app/main.py](../../app/main.py) перетворює
  відоме ім'я обмеження на 409 зі зрозумілим текстом. Невідоме обмеження — помилка коду, воно лишається 500.
- Відкат після 409 перевіряє тест `test_conflict_after_insert_rolls_back`. Створення картки спершу зменшує
  `card_slots` (`take_slot`), потім INSERT падає на унікальному індексі, клієнт отримує 409. Тест порівнює
  кількість карток і `card_slots` колоди до й після: обидва однакові, тобто відкочено й UPDATE, який уже
  встиг виконатися.
- `/healthz` перевіряє з'єднання `select 1` з тайм-аутом 2 с ([evidence/db_up.txt](evidence/db_up.txt)):

```text
$ docker compose exec db psql -U app -d flashcards -c "select 1"
 ?column? 
----------
        1
(1 row)

$ curl -i localhost:8000/healthz
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:38:20 GMT
server: uvicorn
content-length: 25
content-type: application/json
x-process-time: 68.9

{"status":"ok","db":"ok"}

$ docker compose stop db; curl -i localhost:8000/healthz
HTTP/1.1 503 Service Unavailable
date: Wed, 16 Dec 2026 14:38:21 GMT
server: uvicorn
content-length: 33
content-type: application/json
x-process-time: 2002.0

{"status":"degraded","db":"down"}
```

## 4. Моделі

Пакет [app/models/](../../app/models/): `base.py` і модуль на сутність. `mypy app/` без помилок, у метаданих
чотири таблиці ([evidence/models.txt](evidence/models.txt); ruff і mypy на кінцевому коді —
[evidence/lint.txt](evidence/lint.txt)):

```text
$ uv run mypy app/
Success: no issues found in 33 source files
$ uv run python -c "from app.models import Base; print(sorted(Base.metadata.tables))"
['attempts', 'cards', 'decks', 'users']
```

```python
# app/models/base.py
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase

# імена ключів та індексів задані наперед: наступна міграція має знати, що прибирати
CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=CONVENTION)
    # час завжди з зоною: сервер і клієнти можуть бути в різних поясах
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB}
```

```python
# app/models/user.py
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.deck import Deck


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    role: Mapped[str] = mapped_column(String(20), server_default="user")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    decks: Mapped[list[Deck]] = relationship(
        back_populates="owner", lazy="raise", passive_deletes=True
    )
```

```python
# app/models/deck.py
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.card import Card
    from app.models.user import User


class Deck(Base):
    __tablename__ = "decks"
    __table_args__ = (
        CheckConstraint("new_per_day <= daily_goal", name="ck_decks_new_within_goal"),
        CheckConstraint("card_slots >= 0", name="ck_decks_card_slots_nonneg"),
        # назва унікальна у власника без огляду на регістр, як перевіряв сервіс у ЛР2
        Index("uq_decks_owner_title", "owner_id", text("lower(title)"), unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), server_default="")
    daily_goal: Mapped[int]
    new_per_day: Mapped[int]
    # довільні налаштування клієнта (тема, голос озвучення); фільтрів по них немає
    settings: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    archived_at: Mapped[datetime | None]
    # скільки карток ще можна додати: ліміт 500 на колоду безкоштовного плану
    card_slots: Mapped[int] = mapped_column(server_default="500")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    owner: Mapped[User] = relationship(back_populates="decks", lazy="raise")
    cards: Mapped[list[Card]] = relationship(
        back_populates="deck", lazy="raise", passive_deletes=True
    )

    @property
    def archived(self) -> bool:
        return self.archived_at is not None
```

```python
# app/models/card.py
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.deck import Deck


class Card(Base):
    __tablename__ = "cards"
    __table_args__ = (UniqueConstraint("deck_id", "front", name="uq_cards_deck_front"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"))
    front: Mapped[str] = mapped_column(String(300))
    back: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    deck: Mapped[Deck] = relationship(back_populates="cards", lazy="raise")
```

```python
# app/models/attempt.py
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        # NULL-ключі різні для PostgreSQL: спроби без ключа не конфліктують
        UniqueConstraint("user_id", "idempotency_key", name="uq_attempts_user_key"),
        CheckConstraint("response_ms >= 0", name="ck_attempts_response_ms_nonneg"),
        # журнал спроб користувача, новіші спершу: найчастіший запит GET /attempts
        Index("ix_attempts_user_answered", "user_id", "answered_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    correct: Mapped[bool]
    response_ms: Mapped[int]
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    answered_at: Mapped[datetime] = mapped_column(server_default=func.now())
```

**Необов'язкові колонки** (`| None` у анотації — `NULL` у базі), по одному реченню:

- `decks.archived_at: datetime | None` — `NULL` означає «колода активна»: у момент створення колоди дати
  архівації ще немає, а API віддає з неї `archived: bool`.
- `attempts.idempotency_key: str | None` — `NULL` означає «клієнт не надіслав `Idempotency-Key`»: такі
  спроби не конфліктують між собою, бо PostgreSQL вважає `NULL` в унікальному обмеженні різними.

Решта колонок обов'язкові. `description` і `settings` мають `server_default` (`''` і `'{}'`), щоб рядок
завжди мав значення, а не «невідомо».

Обмеження з явними іменами: `ck_decks_new_within_goal`, `ck_decks_card_slots_nonneg` (лічильник),
`ck_attempts_response_ms_nonneg`, унікальні `uq_decks_owner_title` (функціональний індекс по
`owner_id, lower(title)`), `uq_cards_deck_front`, `uq_attempts_user_key`. Складений індекс під найчастіший
фільтр — `ix_attempts_user_answered (user_id, answered_at, id)`. Ключі та індекси без явного імені називає
`naming_convention` у `Base`. Усі зв'язки `back_populates` і `lazy="raise"`: забутий `options()` падає з
назвою поля, а не робить тихий запит.

## 5. Відтворення схеми на чистій базі

Окремий порожній контейнер PostgreSQL 17 на порту 5441: upgrade head, одна голова, downgrade base, знову
upgrade head, `alembic check`, `\dt`. Після цього застосунок на цій базі відповідає на запити
([evidence/clean_db.txt](evidence/clean_db.txt)):

```text
$ docker run -d --name fc-clean -e POSTGRES_USER=app -e POSTGRES_PASSWORD=app -e POSTGRES_DB=flashcards -p 5441:5432 postgres:17 > /dev/null
$ export DATABASE_URL=postgresql+asyncpg://app:app@localhost:5441/flashcards
$ docker exec fc-clean psql -U app -d flashcards -c '\dt'   # порожня база
Did not find any relations.
$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> f712be90b1a4, initial schema
INFO  [alembic.runtime.migration] Running upgrade f712be90b1a4 -> cb661891c844, deck card slots, attempts index
$ uv run alembic heads
cb661891c844 (head)
$ uv run alembic current
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
cb661891c844 (head)
$ uv run alembic downgrade base
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running downgrade cb661891c844 -> f712be90b1a4, deck card slots, attempts index
INFO  [alembic.runtime.migration] Running downgrade f712be90b1a4 -> , initial schema
$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> f712be90b1a4, initial schema
INFO  [alembic.runtime.migration] Running upgrade f712be90b1a4 -> cb661891c844, deck card slots, attempts index
$ uv run alembic check
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.schemas
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.tables
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.types
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.constraints
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.defaults
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.comments
INFO  [alembic.ddl.postgresql] Detected sequence named 'cards_id_seq' as owned by integer column 'cards(id)', assuming SERIAL and omitting
INFO  [alembic.ddl.postgresql] Detected sequence named 'users_id_seq' as owned by integer column 'users(id)', assuming SERIAL and omitting
INFO  [alembic.ddl.postgresql] Detected sequence named 'attempts_id_seq' as owned by integer column 'attempts(id)', assuming SERIAL and omitting
INFO  [alembic.ddl.postgresql] Detected sequence named 'decks_id_seq' as owned by integer column 'decks(id)', assuming SERIAL and omitting
No new upgrade operations detected.
$ docker exec fc-clean psql -U app -d flashcards -c '\dt'
            List of relations
 Schema |      Name       | Type  | Owner 
--------+-----------------+-------+-------
 public | alembic_version | table | app
 public | attempts        | table | app
 public | cards           | table | app
 public | decks           | table | app
 public | users           | table | app
(5 rows)

$ uv run uvicorn app.main:app --port 8000   # окремий термінал, DATABASE_URL той самий
$ curl -s localhost:8000/healthz
{"status":"ok","db":"ok"}
$ curl -s -X POST localhost:8000/api/v1/decks -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"title":"Перша"}'
{"title":"Перша","description":"","daily_goal":20,"new_per_day":10,"settings":{},"id":1,"owner_id":2,"archived":false,"card_slots":500,"created_at":"2026-12-17T00:45:34.414458Z"}
```

`alembic check` на кінцевому ланцюгу: «No new upgrade operations detected», тобто моделі й схема з
міграцій збігаються (рядки `Detected sequence … assuming SERIAL` — інформаційні: Alembic упізнав
автоінкремент первинних ключів).

Ті самі кроки на робочій базі через make ([evidence/make.txt](evidence/make.txt)):

```text
$ make migrate
docker compose up -d --wait db
 Container flashcards-db-1 Running 
 Container flashcards-db-1 Waiting 
 Container flashcards-db-1 Healthy 
uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
$ make reset
docker compose up -d --wait db
 Container flashcards-db-1 Running 
 Container flashcards-db-1 Waiting 
 Container flashcards-db-1 Healthy 
uv run alembic downgrade base
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running downgrade cb661891c844 -> f712be90b1a4, deck card slots, attempts index
INFO  [alembic.runtime.migration] Running downgrade f712be90b1a4 -> , initial schema
uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> f712be90b1a4, initial schema
INFO  [alembic.runtime.migration] Running upgrade f712be90b1a4 -> cb661891c844, deck card slots, attempts index
$ make seed
docker compose up -d --wait db
 Container flashcards-db-1 Running 
 Container flashcards-db-1 Waiting 
 Container flashcards-db-1 Healthy 
uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
uv run python -m scripts.seed
decks=120 cards=3600 attempts=36000
```

Чистий клон гілки (`git clone -b lab-04`, `uv sync`, `make run`) підняв власний порожній контейнер, накотив
обидві ланки й відповів 200 на `/healthz` і 201 на `POST /api/v1/decks`
([evidence/clean_clone.txt](evidence/clean_clone.txt); порт бази 5442, бо 5440 зайнятий робочою базою).

Перша чернетка ([evidence/migration1_draft.py.txt](evidence/migration1_draft.py.txt)) у `upgrade()` містила
`create_table` для всіх чотирьох таблиць і жодного `drop_table`; `drop_table` є лише в `downgrade()`, як і
має бути. Руками додано лише `INSERT` трьох користувачів для заглушки `X-User-Id` (позначено `shortcut:`,
приберуться з реєстрацією в ЛР5). Вперед, назад і знову вперед першу ланку проведено одразу після створення
([evidence/migration1.txt](evidence/migration1.txt)).

## 6. Друга міграція: обов'язкова колонка в таблиці з рядками

Чернетка `alembic revision --autogenerate` ([evidence/migration2_draft.py.txt](evidence/migration2_draft.py.txt)):

```python
    op.add_column(
        "decks", sa.Column("card_slots", sa.Integer(), server_default="500", nullable=False)
    )
```

Що в ній не так:

1. Вона б виконалась, але **з неправильними даними**: PostgreSQL заповнив би всі 120 наявних колод числом
   500, хоча в кожній уже 30 карток (правильно — 470).
2. `CHECK (card_slots >= 0)` у чернетці немає: autogenerate не бачить CHECK-обмежень.

Виправлена міграція ([migrations/versions/cb661891c844_deck_card_slots_attempts_index.py](../../migrations/versions/cb661891c844_deck_card_slots_attempts_index.py)):

```python
"""deck card slots, attempts index

Revision ID: cb661891c844
Revises: f712be90b1a4
Create Date: 2026-12-16 15:45:20.604191

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "cb661891c844"
down_revision: str | Sequence[str] | None = "f712be90b1a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Лічильник вільних місць у колоді та індекс журналу спроб."""
    # 1. колонка спершу NULL: у таблиці вже є колоди, і правильне значення в кожної своє
    op.add_column("decks", sa.Column("card_slots", sa.Integer(), nullable=True))
    # 2. заповнення чистим SQL, а не моделлю: модель згодом зміниться, міграція — ні
    op.execute(
        "UPDATE decks SET card_slots ="
        " greatest(0, 500 - (SELECT count(*) FROM cards WHERE cards.deck_id = decks.id))"
    )
    # 3. лише тепер NOT NULL; server_default — для нових колод
    op.alter_column("decks", "card_slots", nullable=False, server_default="500")
    # autogenerate не бачить CHECK: додано руками
    op.create_check_constraint("ck_decks_card_slots_nonneg", "decks", "card_slots >= 0")
    op.create_index(
        "ix_attempts_user_answered", "attempts", ["user_id", "answered_at", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_attempts_user_answered", table_name="attempts")
    op.drop_constraint("ck_decks_card_slots_nonneg", "decks", type_="check")
    op.drop_column("decks", "card_slots")
```

Чому саме такий порядок трьох кроків:

1. **Колонка `nullable=True`.** У таблиці вже є рядки, і правильне значення в кожного своє, тому одного
   спільного значення за замовчуванням немає. Якщо додати `NOT NULL` одним кроком без значення, база
   відмовить: `column ... contains null values` (відтворено нижче).
2. **Заповнення `op.execute()` чистим SQL.** Модель відображає схему сьогодні, а міграція виконається
   колись на базі, де моделі вже інші. SQL не залежить від коду застосунку. `greatest(0, …)` не дає
   порушити CHECK колодам, у яких понад 500 карток. Ціна: у такої колоди 0 місць, а кожне видалення картки
   повертає +1, тож рівність «карток + місць = 500» для неї не діє. На момент міграції таких колод не було
   (у кожній 30 карток, див. нижче).
3. **Лише потім `NOT NULL` і `server_default`.** Тепер у кожному рядку є значення, а нові колоди отримують
   500 від бази.

Застосування на базі з 120 колодами ([evidence/migration2.txt](evidence/migration2.txt)):

```text
$ docker compose exec db psql -U app -d flashcards -c "select count(*) from decks"   # рядки вже є
 count 
-------
   120
(1 row)

$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade f712be90b1a4 -> cb661891c844, deck card slots, attempts index
$ docker compose exec db psql -U app -d flashcards -c "select card_slots, count(*) from decks group by 1"
 card_slots | count 
------------+-------
        470 |   120
(1 row)

$ uv run alembic heads
cb661891c844 (head)
$ uv run alembic check
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.schemas
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.tables
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.types
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.constraints
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.defaults
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.comments
No new upgrade operations detected.

# чому не одним кроком: NOT NULL без значення на таблиці з рядками (у транзакції з відкотом)
$ docker compose exec db psql -U app -d flashcards -c "BEGIN; ALTER TABLE decks ADD COLUMN probe integer NOT NULL; ROLLBACK;"
BEGIN
ERROR:  column "probe" of relation "decks" contains null values
```

## 7. Індекс: EXPLAIN ANALYZE до й після

Запит — той, що виконує `GET /api/v1/attempts` для журналу спроб: свої спроби, новіші спершу. Дані —
`scripts/seed.py` ([evidence/seed.txt](evidence/seed.txt)): 120 колод, 3600 карток, 36 000 спроб (30 000 у ann).

До індексу ([evidence/explain_before.txt](evidence/explain_before.txt)):

```text
$ docker compose exec db psql -U app -d flashcards -c "EXPLAIN ANALYZE SELECT * FROM attempts WHERE user_id = 2 ORDER BY answered_at DESC, id DESC LIMIT 20;"   # до індексу
                                                        QUERY PLAN                                                        
--------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=1513.48..1513.53 rows=20 width=243) (actual time=9.399..9.404 rows=20 loops=1)
   ->  Sort  (cost=1513.48..1588.49 rows=30007 width=243) (actual time=9.397..9.400 rows=20 loops=1)
         Sort Key: answered_at DESC, id DESC
         Sort Method: top-N heapsort  Memory: 27kB
         ->  Seq Scan on attempts  (cost=0.00..715.00 rows=30007 width=243) (actual time=0.017..5.928 rows=30000 loops=1)
               Filter: (user_id = 2)
               Rows Removed by Filter: 6000
 Planning Time: 0.796 ms
 Execution Time: 9.457 ms
(9 rows)
```

Після `ix_attempts_user_answered (user_id, answered_at, id)` ([evidence/explain_after.txt](evidence/explain_after.txt)):

```text
$ docker compose exec db psql -U app -d flashcards -c "EXPLAIN ANALYZE SELECT * FROM attempts WHERE user_id = 2 ORDER BY answered_at DESC, id DESC LIMIT 20;"   # після індексу
                                                                         QUERY PLAN                                                                          
-------------------------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=0.29..1.57 rows=20 width=243) (actual time=0.084..0.223 rows=20 loops=1)
   ->  Index Scan Backward using ix_attempts_user_answered on attempts  (cost=0.29..1913.55 rows=29976 width=243) (actual time=0.082..0.218 rows=20 loops=1)
         Index Cond: (user_id = 2)
 Planning Time: 1.120 ms
 Execution Time: 0.275 ms
(5 rows)
```

| | План | Execution Time |
|---|---|---|
| до | Seq Scan по 36 000 рядках + top-N heapsort | 9,457 мс |
| після | Index Scan Backward, читає 20 рядків | 0,275 мс |

`id` у хвості індексу збігається з хвостом `ORDER BY answered_at DESC, id DESC`, тому база не сортує взагалі:
індекс уже впорядкований, вона читає його з кінця й зупиняється на 20-му рядку.

Чому індекс саме такий. Кожен запит колекції має неявний фільтр власника (`user_id = …`, з ЛР3 — правило
«чуже не видно»), а журнал спроб — найчастіший і найбільший перелік. Явні фільтри `card_id` і `correct`
звужують і без того відсортований за індексом потік; окремий індекс під них при 10 спробах на картку
(`ATTEMPTS_PER_CARD` у `scripts/seed.py`) не окупається. Для колод фільтр власника вже покриває унікальний
індекс `uq_decks_owner_title (owner_id, lower(title))`.

Сторінка — не весь запит: для `total` обробник рахує `count(*)` з тим самим фільтром
([evidence/explain_count.txt](evidence/explain_count.txt), чиста база з тим самим `seed.py`; колод 121, бо
там уже була колода «Перша» з розділу 5):

```text
# та сама чиста база fc-clean (порт 5441) після clean_db.txt, DATABASE_URL на неї
$ uv run python -m scripts.seed
decks=121 cards=3600 attempts=36000
$ docker exec fc-clean psql -U app -d flashcards -c "EXPLAIN ANALYZE SELECT count(*) FROM attempts WHERE user_id = 2;"   # total для GET /attempts, індекс уже є
                                                    QUERY PLAN                                                    
------------------------------------------------------------------------------------------------------------------
 Aggregate  (cost=789.95..789.96 rows=1 width=8) (actual time=8.245..8.246 rows=1 loops=1)
   ->  Seq Scan on attempts  (cost=0.00..715.00 rows=29980 width=0) (actual time=0.019..6.221 rows=30000 loops=1)
         Filter: (user_id = 2)
         Rows Removed by Filter: 6000
 Planning Time: 0.627 ms
 Execution Time: 8.355 ms
(6 rows)
```

Для `count(*)` планувальник свідомо лишає Seq Scan: спроби ann — 30 000 з 36 000 рядків, тобто більша
частина таблиці, і послідовне читання дешевше за обхід індексу. Тож `total` коштує кілька мілісекунд на
кожен запит сторінки; якщо журнал виросте, `total` для спроб заміниться курсором без загальної кількості
(див. ЛР3, розділ 6.1).

## 8. N+1 у списку колод

Список колод віддає в кожній колоді `cards_count`. Перша реалізація (коміт `7b111cc`) рахувала його окремим
`SELECT count(*)` на кожну колоду сторінки. Вимір: `GET /api/v1/decks?limit=50` від ann (100 колод по 30
карток). Лог — з `DB_ECHO=true`. Час — окремий запуск без журналу SQL: 3 розігрівальні та 20 послідовних
запитів, `X-Process-Time`. Медіана — середнє двох середніх значень із 20
([evidence/medians.txt](evidence/medians.txt)); у фрагменті нижче скрипт вимірювання показав її з одним
знаком після крапки (105.9 і 20.6) через округлення числа з плаваючою крапкою.

| | SELECT на запит | медіана X-Process-Time |
|---|---|---|
| до | 53 (користувач + total + сторінка + 50 × count) | 105,95 мс |
| після | 3 (користувач + total + сторінка з агрегатом) | 20,65 мс |

```text
# N+1 у GET /api/v1/decks?limit=50 (ann: 100 колод по 30 карток). Лог — DB_ECHO=true, один запит.
# Час — окремий запуск без echo: 3 розігрівальні + 20 послідовних запитів, X-Process-Time.

## ДО (коміт 7b111cc: cards_count окремим SELECT на кожну колоду)
SELECT у журналі SQL: 53  (1 користувач + 1 total + 1 сторінка + 50 count)
X-Process-Time, мс (20 запитів): 105.6 98.1 97.2 134.7 123.1 133.4 96.2 119.8 126.5 103.5 98.5 106.3 96.3 96.8 110.3 110.6 95.4 146.7 100.7 111.6
медіана: 105.9 мс
--- фрагмент логу: перші 6 SELECT ---
2026-12-16 15:46:47,369 INFO sqlalchemy.engine.Engine BEGIN (implicit)
2026-12-16 15:46:47,370 INFO sqlalchemy.engine.Engine SELECT users.id, users.email, users.role, users.created_at 
FROM users 
WHERE users.id = $1::INTEGER
2026-12-16 15:46:47,370 INFO sqlalchemy.engine.Engine [cached since 0.4308s ago] (2,)
2026-12-16 15:46:47,374 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM decks 
WHERE decks.owner_id = $1::INTEGER
2026-12-16 15:46:47,374 INFO sqlalchemy.engine.Engine [cached since 0.422s ago] (2,)
2026-12-16 15:46:47,377 INFO sqlalchemy.engine.Engine SELECT decks.id, decks.owner_id, decks.title, decks.description, decks.daily_goal, decks.new_per_day, decks.settings, decks.archived_at, decks.card_slots, decks.created_at 
FROM decks 
WHERE decks.owner_id = $1::INTEGER ORDER BY decks.created_at, decks.id 
 LIMIT $2::INTEGER OFFSET $3::INTEGER
2026-12-16 15:46:47,377 INFO sqlalchemy.engine.Engine [cached since 0.4186s ago] (2, 50, 0)
2026-12-16 15:46:47,381 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM cards 
WHERE cards.deck_id = $1::INTEGER
2026-12-16 15:46:47,381 INFO sqlalchemy.engine.Engine [cached since 0.4158s ago] (220,)
2026-12-16 15:46:47,384 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM cards 
WHERE cards.deck_id = $1::INTEGER
2026-12-16 15:46:47,385 INFO sqlalchemy.engine.Engine [cached since 0.4192s ago] (219,)
2026-12-16 15:46:47,387 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM cards 
WHERE cards.deck_id = $1::INTEGER
2026-12-16 15:46:47,387 INFO sqlalchemy.engine.Engine [cached since 0.422s ago] (218,)
... ще 47 таких самих SELECT count(*) FROM cards WHERE cards.deck_id = $1 ...
--- кінець логу ---
2026-12-16 15:46:47,492 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM cards 
WHERE cards.deck_id = $1::INTEGER
2026-12-16 15:46:47,492 INFO sqlalchemy.engine.Engine [cached since 0.5267s ago] (171,)
2026-12-16 15:46:47,495 INFO sqlalchemy.engine.Engine COMMIT
INFO:     127.0.0.1:64922 - "GET /api/v1/decks?limit=50 HTTP/1.1" 200 OK

## ПІСЛЯ (агрегат count(cards.id) з LEFT OUTER JOIN ... GROUP BY decks.id)
SELECT у журналі SQL: 3
X-Process-Time, мс (20 запитів): 20.8 32.2 34.4 19.2 21.2 21.5 17.9 20.8 18.9 18.4 19.7 21.8 20.8 20.5 22.1 19.7 18.2 20.9 16.4 18.3
медіана: 20.6 мс
--- лог повністю ---
2026-12-16 15:48:03,667 INFO sqlalchemy.engine.Engine BEGIN (implicit)
2026-12-16 15:48:03,668 INFO sqlalchemy.engine.Engine SELECT users.id, users.email, users.role, users.created_at 
FROM users 
WHERE users.id = $1::INTEGER
2026-12-16 15:48:03,668 INFO sqlalchemy.engine.Engine [cached since 0.4785s ago] (2,)
2026-12-16 15:48:03,672 INFO sqlalchemy.engine.Engine SELECT count(*) AS count_1 
FROM decks 
WHERE decks.owner_id = $1::INTEGER
2026-12-16 15:48:03,673 INFO sqlalchemy.engine.Engine [cached since 0.4605s ago] (2,)
2026-12-16 15:48:03,676 INFO sqlalchemy.engine.Engine SELECT decks.id, decks.owner_id, decks.title, decks.description, decks.daily_goal, decks.new_per_day, decks.settings, decks.archived_at, decks.card_slots, decks.created_at, count(cards.id) AS count_1 
FROM decks LEFT OUTER JOIN cards ON cards.deck_id = decks.id 
WHERE decks.owner_id = $1::INTEGER GROUP BY decks.id ORDER BY decks.created_at, decks.id 
 LIMIT $2::INTEGER OFFSET $3::INTEGER
2026-12-16 15:48:03,676 INFO sqlalchemy.engine.Engine [cached since 0.4524s ago] (2, 50, 0)
2026-12-16 15:48:03,685 INFO sqlalchemy.engine.Engine COMMIT
INFO:     127.0.0.1:54718 - "GET /api/v1/decks?limit=50 HTTP/1.1" 200 OK
```

**Чому агрегат, а не `selectinload`.** Відповіді потрібне лише число карток, а не самі картки.
`selectinload(Deck.cards)` теж прибрав би N+1 — 4 запити (користувач, total, сторінка, картки) замість 53, але витягнув би 50 × 30 = 1500 рядків карток
лише заради `len()`, і цей обсяг ріс би разом із колодами. `count(cards.id)` з `LEFT OUTER JOIN` рахує в
базі й повертає по одному числу на колоду. `outerjoin`, а не `join`: зі звичайним join колоди без карток
зникли б зі сторінки. `joinedload` з `limit` для колекції не підходить: LIMIT обмежив би рядки JOIN, а не
колоди.

Результат закріплено тестом `tests/test_n_plus_one.py`: кількість SELECT на сторінку ≤ 3. На коді «до» тест
падав (`assert len(selects) <= 3`), після виправлення проходить.

## 9. Гонка на лічильнику `card_slots`

**Як запускалось.** [scripts/race.py](../../scripts/race.py) проти сервера на :8000 (один процес uvicorn).
Кожна з 20 спроб створює колоду і SQL-ом лишає їй одне вільне місце (`card_slots = 1`). Потім через
`asyncio.gather` надсилає **дві одночасні** `POST /decks/{id}/cards` з різними питаннями. Після цього скрипт
читає `card_slots` і кількість карток, а колоду видаляє.

**Без блокування** (коміт `9dae27e`): сервіс читав колоду, перевіряв `card_slots == 0` і зменшував значення в
Python (`deck.card_slots -= 1`). ORM записував у базу вже обчислене число. Обидва запити прочитали 1, обидва
записали 0.

**Механізм виправлення** (коміт `114230d`) — атомарний `UPDATE` з умовою в
[app/repositories/card.py](../../app/repositories/card.py):

```python
stmt = (
    update(Deck)
    .where(Deck.id == deck_id, Deck.card_slots > 0)
    .values(card_slots=Deck.card_slots - 1)
    .returning(Deck.id)
)
```

Перевірка й зміна стоять в одному операторі. Другий запит чекає на блокування рядка, яке тримає перший до
COMMIT. Потім PostgreSQL (READ COMMITTED) перевіряє умову `card_slots > 0` на новій версії рядка, бачить 0,
не повертає рядка, і сервіс відповідає 409. `with_for_update()` теж спрацював би, але потребує окремого
SELECT і довше тримає блокування; одного UPDATE досить.

Результат ([evidence/race.txt](evidence/race.txt)):

```text
$ uv run python -m scripts.race 20   # до виправлення: прочитати -> перевірити -> зменшити в Python
 18 × коди [201, 201], карток 2, card_slots 0
  2 × коди [201, 409], карток 1, card_slots 0

$ uv run python -m scripts.race 20   # після: UPDATE ... WHERE card_slots > 0 RETURNING id
 20 × коди [201, 409], карток 1, card_slots 0
```

| | Коди двох запитів | Карток | card_slots |
|---|---|---|---|
| до (20 спроб) | 18 × [201, 201], 2 × [201, 409] | 2 у 18 спробах із 20 | 0 |
| після (20 спроб) | 20 × [201, 409] | 1 | 0 |

Два прогони «до» з [201, 409] не суперечать гонці: там запити не перетнулися в часі (другий прочитав колоду
вже після COMMIT першого й побачив 0). Гонка ймовірнісна, тому скрипт робить 20 спроб, а не одну.

`CHECK (card_slots >= 0)` жодного разу не спрацював: до виправлення кожен запит записував 0, тобто
обмеження не порушувалось, а дані все одно були зіпсовані (дві картки на одне місце). Після виправлення
перевірку робить умова `WHERE`, а CHECK лишається останнім захистом. Тест
`tests/test_race.py::test_last_slot_goes_to_one_of_two` запускає дві окремі сесії з реальними COMMIT. На
наївному коді він падав (`['Card', 'Card'] == ['Card', 'Conflict']`), на виправленому проходить.

## 10. Рев'ю й виправлення

Після всіх кроків рев'ю знайшло дві помилки, обидві перевірені на живому сервері
([evidence/review.txt](evidence/review.txt)):

1. id більший за межу PostgreSQL `integer` (у шляху, параметрі, тілі, заголовку) давав **500** — помилку
   драйвера. Тепер межі `ge=1, le=2147483647` у `Path`, `Header` і схемах дають 422.
2. Паралельний повтор `POST /attempts` з тим самим `Idempotency-Key` давав 409 у 9 з 10 пар: обидва запити
   не бачили рядок один одного, другий падав на унікальному індексі. Тепер вставка йде через
   `INSERT … ON CONFLICT DO NOTHING RETURNING`: другий запит чекає на індексі й повертає першу спробу.
   Результат — 10 з 10 пар `(201, 201)` з тим самим id.

## 11. Тести

Тести працюють з тестовою базою `flashcards_test` у тому самому контейнері. Схема створюється тим самим
ланцюгом міграцій (`alembic upgrade head` у фікстурі), а не `create_all()`. Кожен тест іде в зовнішній
транзакції з відкотом; транзакція запиту в ньому стає SAVEPOINT. Тести гонок відкривають окремі сесії з
реальними COMMIT і прибирають за собою. Повний вивід: [evidence/pytest.txt](evidence/pytest.txt).

```text
$ uv run pytest -v
...
tests/test_n_plus_one.py::test_deck_list_queries_do_not_grow_with_page PASSED [ 71%]
tests/test_race.py::test_last_slot_goes_to_one_of_two PASSED             [ 73%]
tests/test_race.py::test_parallel_retry_with_same_key_gets_first_attempt PASSED [ 75%]
tests/test_repositories.py::test_deck_page_sees_only_owner_and_sorts PASSED [ 76%]
tests/test_rules.py::test_conflict_after_insert_rolls_back PASSED        [ 85%]
tests/test_rules.py::test_id_beyond_integer_is_422[path] PASSED          [ 87%]
tests/test_rules.py::test_id_beyond_integer_is_422[query-deck] PASSED    [ 89%]
tests/test_rules.py::test_id_beyond_integer_is_422[query-card] PASSED    [ 91%]
tests/test_rules.py::test_id_beyond_integer_is_422[body] PASSED          [ 92%]
tests/test_rules.py::test_id_beyond_integer_is_422[header] PASSED        [ 94%]
...
======================== 56 passed, 1 warning in 6.70s ========================
```

Тест репозиторію без HTTP проти наскрізних ([evidence/durations.txt](evidence/durations.txt), рядки `call`;
медіана — [evidence/medians.txt](evidence/medians.txt)). Порівнювати чесно лише подібну роботу: сторінка
колод із сортуванням за назвою через репозиторій (`test_deck_page_sees_only_owner_and_sorts`) — 0,05 с,
подібна вибірка через HTTP (`test_sort_and_stable_pages`: сторінка колод із сортуванням за назвою) — 0,11 с. Медіана всіх 30 наскрізних
тестів — 0,03 с, тобто менша за тест репозиторію: більшість наскрізних тестів —
відмови 422, які до бази не доходять. Різниця вийшла меншою, ніж у методичці (десятки проти сотень
мілісекунд): `ASGITransport` викликає застосунок у тому самому процесі без мережі, тож основну частину часу
обидва види тестів витрачають на ту саму базу.

Особливість, знайдена тестами: `now()` у PostgreSQL — час початку транзакції. У тесті всі запити йдуть
однією транзакцією, тому `created_at` двох колод однаковий. Тест фільтра `created_after` тепер зсуває
«стару» колоду в минуле SQL-ом.

## 12. Висновки

- Схему відтворює одна команда (`make migrate` / `make run`) з порожньої бази. Ланцюг із двох ланок проходить
  вперед, назад і знову вперед, голова одна.
- Межа транзакції одна: `get_session` з `scope="function"`, тож COMMIT відбувається до відповіді.
- Друга міграція заповнює нову обов'язкову колонку правильними значеннями, а не значенням за замовчуванням.
- Індекс під найчастіший запит: 9,457 → 0,275 мс; N+1: 53 → 3 запити, 105,95 → 20,65 мс; гонка: дві
  картки на одне місце → 201 + 409.

## Скріншоти

Усі знімки — з реальних запусків: термінальні — це вміст файлів `evidence/`, знімки Swagger зроблено на сервісі :8004 з власним контейнером PostgreSQL (порт 5454).

1. Swagger UI /docs: усі маршрути сервісу на :8004 з базою

![Swagger UI /docs: усі маршрути сервісу на :8004 з базою](screenshots/swagger_docs.png)

2. GET /healthz: 200, з'єднання з базою встановлене (крок 1)

![GET /healthz: 200, з'єднання з базою встановлене (крок 1)](screenshots/swagger_healthz_200.png)

3. select 1 у psql, /healthz, alembic current = heads (одна голова), \dt, \d decks і \d attempts з іменованими CHECK, індексами й FK (кроки 1, 2, 4, 5)

![select 1 у psql, /healthz, alembic current = heads (одна голова), \dt, \d decks і \d attempts з іменованими CHECK, індексами й FK (кроки 1, 2, 4, 5)](screenshots/live_schema.png)

4. Лістинг моделей User і Deck: `| None`, іменовані обмеження, lazy="raise" (крок 2)

![Лістинг моделей User і Deck: `| None`, іменовані обмеження, lazy="raise" (крок 2)](screenshots/models_user_deck.png)

5. Лістинг моделей Card і Attempt (крок 2)

![Лістинг моделей Card і Attempt (крок 2)](screenshots/models_card_attempt.png)

6. ruff і mypy без помилок (крок 2)

![ruff і mypy без помилок (крок 2)](screenshots/lint.png)

7. У app/api/ немає select( і commit() (кроки 3, 7)

![У app/api/ немає select( і commit() (кроки 3, 7)](screenshots/grep_api.png)

8. POST /decks зі Swagger: 201, транзакція завершилась COMMIT до відповіді (крок 3)

![POST /decks зі Swagger: 201, транзакція завершилась COMMIT до відповіді (крок 3)](screenshots/swagger_post_deck_201.png)

9. POST /decks/{id}/cards: 201 (крок 3)

![POST /decks/{id}/cards: 201 (крок 3)](screenshots/swagger_post_card_201.png)

10. Повтор тієї ж картки: 409, відкат після INSERT (крок 3)

![Повтор тієї ж картки: 409, відкат після INSERT (крок 3)](screenshots/swagger_post_card_409.png)

11. Те саме з curl і psql: кількість карток і card_slots до й після 409 однакові (крок 3)

![Те саме з curl і psql: кількість карток і card_slots до й після 409 однакові (крок 3)](screenshots/live_rollback.png)

12. select 1, /healthz 200 і 503 при зупиненій базі (крок 1)

![select 1, /healthz 200 і 503 при зупиненій базі (крок 1)](screenshots/db_up.png)

13. Чернетка першої міграції: create_table для всіх таблиць (крок 4)

![Чернетка першої міграції: create_table для всіх таблиць (крок 4)](screenshots/migration1_draft.png)

14. Перша ланка: вперед, назад, знову вперед (крок 4)

![Перша ланка: вперед, назад, знову вперед (крок 4)](screenshots/migration1.png)

15. Чиста база: upgrade head, heads, downgrade base, upgrade, alembic check, \dt, запуск застосунку (крок 5)

![Чиста база: upgrade head, heads, downgrade base, upgrade, alembic check, \dt, запуск застосунку (крок 5)](screenshots/clean_db.png)

16. make migrate, make reset, make seed (крок 5)

![make migrate, make reset, make seed (крок 5)](screenshots/make.png)

17. Чистий клон гілки: uv sync, make run, /healthz і POST (запуск з нуля)

![Чистий клон гілки: uv sync, make run, /healthz і POST (запуск з нуля)](screenshots/clean_clone.png)

18. Чернетка другої міграції від autogenerate (крок 6)

![Чернетка другої міграції від autogenerate (крок 6)](screenshots/migration2_draft.png)

19. Виправлена міграція: nullable, UPDATE через op.execute, NOT NULL, CHECK, індекс (крок 6)

![Виправлена міграція: nullable, UPDATE через op.execute, NOT NULL, CHECK, індекс (крок 6)](screenshots/migration2_fixed.png)

20. Накочування на базі з 120 колодами без помилки contains null values (крок 6)

![Накочування на базі з 120 колодами без помилки contains null values (крок 6)](screenshots/migration2.png)

21. Seed: 120 колод, 3600 карток, 36 000 спроб (крок 8)

![Seed: 120 колод, 3600 карток, 36 000 спроб (крок 8)](screenshots/seed.png)

22. EXPLAIN ANALYZE до індексу: Seq Scan, 9,457 мс (крок 6)

![EXPLAIN ANALYZE до індексу: Seq Scan, 9,457 мс (крок 6)](screenshots/explain_before.png)

23. EXPLAIN ANALYZE після індексу: Index Scan Backward, 0,275 мс (крок 6)

![EXPLAIN ANALYZE після індексу: Index Scan Backward, 0,275 мс (крок 6)](screenshots/explain_after.png)

24. Повторне вимірювання на новій базі: індекс прибрано в транзакції з ROLLBACK (19,182 мс), з індексом (0,095 мс) (крок 6)

![Повторне вимірювання на новій базі: індекс прибрано в транзакції з ROLLBACK (19,182 мс), з індексом (0,095 мс) (крок 6)](screenshots/live_explain.png)

25. EXPLAIN ANALYZE count(*) для total: Seq Scan свідомо (крок 6)

![EXPLAIN ANALYZE count(*) для total: Seq Scan свідомо (крок 6)](screenshots/explain_count.png)

26. N+1: лог SQL і час до й після, 53 і 3 запити (крок 8)

![N+1: лог SQL і час до й після, 53 і 3 запити (крок 8)](screenshots/n_plus_one.png)

27. Розрахунок медіан X-Process-Time (крок 8)

![Розрахунок медіан X-Process-Time (крок 8)](screenshots/medians.png)

28. GET /decks?limit=5 з cards_count після виправлення N+1 (крок 8)

![GET /decks?limit=5 з cards_count після виправлення N+1 (крок 8)](screenshots/swagger_list_decks_200.png)

29. Гонка: до виправлення 18 з 20 пар [201, 201], після 20 з 20 [201, 409] (крок 8)

![Гонка: до виправлення 18 з 20 пар [201, 201], після 20 з 20 [201, 409] (крок 8)](screenshots/race.png)

30. Гонка на новому прогоні, :8004: 20 з 20 пар [201, 409], card_slots 0 (крок 8)

![Гонка на новому прогоні, :8004: 20 з 20 пар [201, 409], card_slots 0 (крок 8)](screenshots/live_race.png)

31. Повний pytest (56 тестів на момент зйомки, крок 3, 7, 8)

![Повний pytest (56 тестів на момент зйомки, крок 3, 7, 8)](screenshots/pytest.png)

32. Свіжий прогін: ruff, mypy, pytest (58 пройшли; у робочій копії є ще два тести з виправлень ЛР3, яких немає в evidence/pytest.txt), --durations=5, grep

![Свіжий прогін: ruff, mypy, pytest (58 пройшли; у робочій копії є ще два тести з виправлень ЛР3, яких немає в evidence/pytest.txt), --durations=5, grep](screenshots/live_checks.png)

33. Тривалість тесту репозиторію проти наскрізних (крок 7)

![Тривалість тесту репозиторію проти наскрізних (крок 7)](screenshots/durations.png)

34. Рев'ю: id поза межею integer і ідемпотентність (розд. 10)

![Рев'ю: id поза межею integer і ідемпотентність (розд. 10)](screenshots/review.png)

