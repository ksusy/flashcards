# Звіт до ЛР9. Вимірювана оптимізація: індекс, курсор, кеш, черга

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 9. Профіль, індекс, курсорна пагінація, кеш і довга операція в черзі
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Репозиторій: <https://github.com/ksusy/flashcards>. Гілка: [lab-09](https://github.com/ksusy/flashcards/tree/lab-09)
  (у методичці — `lab-09-perf`; назва за правилом репозиторію — за номером роботи).
- Запуск: `uv sync`, `make run` (PostgreSQL і Redis у docker, міграції, робітник черги фоном, сервіс).
  Робітник окремо: `make worker` = `uv run dramatiq app.worker --processes 1 --threads 2`, або в контейнері:
  `docker compose --profile worker up -d --build worker`.
- Машина вимірювань та сама, що в ЛР1 (Ryzen 7 5825U, Windows 11), сервер — один процес uvicorn,
  PostgreSQL 17 і Redis 7 у Docker Desktop.

Відображення варіанта на предметну область: індекс — під журнал спроб за карткою й каскадне видалення
колоди; кеш — статистика навчання користувача; курсор — журнал спроб; черга — генерація карток із тексту
(кожен рядок «питання — відповідь» стає карткою).

## 0. Мета, умови й технології

**Мета.** Знайти справжнє вузьке місце власного сервісу й усунути його вимірюваним способом: кожна зміна
(індекс, курсор, кеш, черга) має пару чисел «до і після», а набір тестів ЛР8 лишається зеленим.

**Що було на вході й на виході.** На вході — функціонально повний сервіс ЛР8 (196 тестів зелені), але жодного
числа про швидкодію й база на кілька сотень рядків. На виході — наповнення 110 тис. спроб, профіль у
заголовках відповіді, індекс у моделі й міграції, курсорна пагінація журналу спроб, кеш статистики з TTL і
знеціненням, генерація карток у черзі (202, `/jobs/{id}`, окремий робітник, ключ ідемпотентності), 210 тестів
на гілці ЛР9 (після злиття з ЛР8 — 243, [pytest_fresh.txt](evidence/pytest_fresh.txt)).

**Технології.** Python 3.12, FastAPI (проміжні обробники, `BackgroundTasks`), SQLAlchemy 2.x (подія
`before_cursor_execute`), Alembic (міграції індексу й `jobs`), PostgreSQL 17 (`EXPLAIN ANALYZE`,
`generate_series`), Redis 7 (кеш і брокер), Dramatiq (черга, повтори), httpx (`scripts/bench.py`), pytest,
ruff, mypy, uv, Docker Compose, Swagger UI.

**Умови методички і де вони виконані:**

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1: ≥ 100 тис. рядків, дати за кілька років, нерівний розподіл (кілька тисяч у двох-трьох) | так: 110 001 спроба, 3 роки, 60 000 / 20 000 / 300×100 | розд. 2, `seed.txt` |
| Крок 1: тести ЛР8 як «нуль» | так: 196 passed | розд. 2, `pytest_before.txt` |
| Крок 2: проміжний обробник ставить `X-Elapsed-ms` | так, застереження: те саме значення в `X-Process-Time` (з ЛР1); `X-Elapsed-ms` додано окремим комітом під текст методички | розд. 3, `fresh_protocol.txt` |
| Крок 2: `X-SQL-Count` на `before_cursor_execute`, у `ContextVar` | так | розд. 3, скріншот Swagger `/stats` |
| Крок 2: скрипт на 200 запитів, p95 а не середнє | так: `scripts/bench.py` | розд. 3, 4, `fresh_run.txt` |
| Крок 3: розклад db / ser з `perf_counter`, діагноз трьох маршрутів із числом | так (чотири діагнози) | розд. 4, `profile_before.txt` |
| Крок 4: `EXPLAIN ANALYZE` до й після, індекс у `__table_args__`, міграція | так: `ix_attempts_card_answered`, `b75f37dbd03d`; `idx_scan` ненульовий | розд. 5, `explain_*.txt`, `fresh_explain.txt` |
| Крок 5: курсор `(answered_at, id)`, кортежі, `limit` 1..100, `items` + `next_cursor`, base64 | так | розд. 6, `pagination.txt` |
| Крок 5: прохід курсором = `count(*)`, без дублів, на однакових `answered_at` | так, тест + навмисна поломка | розд. 6, `cursor_break.txt` |
| Крок 6: кеш — ключ із версією й користувачем, TTL з розкидом, видалення в записі, лічильники | так | розд. 7, `cache.txt` |
| Крок 6: 2-й запит `X-SQL-Count` 0–1, TTL ≠ −1, влучань ≥ 70 % | так: 1, TTL 58–63, 200 з 201 | розд. 7, `fresh_run.txt` |
| Крок 6: тест знецінення | так | розд. 7, 9, `cache_break.txt` |
| Крок 7: `jobs`, 202 + `Location`, `GET /jobs/{id}`, чужа задача — 404 | так | розд. 8, `jobs.txt`, `fresh_protocol.txt` |
| Крок 7: без робітника `queued`, повідомлення в брокері | так | розд. 8, `jobs.txt` |
| Крок 7: команда робітника в README і docker-compose | так: у README і `Makefile` (`make worker`, `make run`); у `docker-compose.yml` сервіс `worker` (профіль `worker`, `Dockerfile` на цій гілці) з командою `dramatiq app.worker --processes 1 --threads 2`; контейнер стартує, у журналі «Worker process is ready for action» | `worker_compose.txt`, скріншот нижче |
| Крок 8: `Idempotency-Key` = первинний ключ `jobs`, унікальність у БД | так: чотири паралельні POST дали один рядок і 3 картки | розд. 8, `fresh_protocol.txt` |
| Крок 8: перша дія задачі — перевірка стану; повтор не дублює (тест) | так | розд. 8, 9 |
| Крок 8: повтори з паузами, `failed` з текстом | так | розд. 8 |
| Крок 8: «`pytest -q` … 21 passed» | у методичці приклад числа; у проєкті 210 (гілка ЛР9) / 243 (з усіма злиттями), усі зелені | розд. 9, `pytest_fresh.txt` |
| Індивідуальне завдання: індекс, кеш, курсор, черга + 3 нові тести | так: 13 тестів ЛР9 | розд. 5–9 |
| Вимоги до звіту: усі 7 пунктів | так | розд. 2, 4, 5, 6, 7, 8, 9, 10 |

**Питання вхідного контролю (коротко; повніше у `reports/lab09-explain.md`):**

1. Серіалізація 120 мс із 1 920: навіть якщо звести її в нуль, виграш не більший за 120 мс (6 %). Перший крок —
   те, що з'їдає решту; діагноз дає профіль, а не здогад.
2. `rows=46` і `Rows Removed by Filter: 1199954`: база прочитала ~1,2 млн рядків заради 46. Це відсутній
   індекс (Seq Scan із фільтром).
3. Індекс `(issued_at DESC, reader_id)` не допомагає: рівність за `reader_id` не стоїть першою, дерево не дає
   вузької ділянки. Правильно: `(reader_id, issued_at DESC)`. У нас — `(card_id, answered_at, id)`.
4. TTL — страховка від пропущеного шляху запису (наповнення, фонова задача, нова функція): без нього
   помилка в знеціненні жила б вічно.
5. Другий користувач побачить дані першого з кодом 200: перевірка токена не змінює спільного ключа. У нас
   ключ `stats:v1:{user_id}`, тест `test_stats_are_personal`.
6. Ключ має бути унікальним: за неунікальною колонкою зі строгою `<` рядки з однаковим значенням, що не
   вмістились на сторінку, губляться назавжди; нестрога `<=` дає дублі. Рішення — кортеж `(answered_at, id)`.
7. Черга гарантує «щонайменше одна доставка». Відсутність дубля забезпечує унікальне обмеження (первинний
   ключ `jobs.id`) у базі, а не `if` у коді.

## 1. Коміти

| Коміт | Що |
|---|---|
| `a345b1c` | чекліст, redis і dramatiq, Redis у docker-compose, `REDIS_URL` |
| `a6979f2` | наповнення 110 тис. спроб |
| `d5837b0` | `X-SQL-Count`, `scripts/bench.py`, агрегат `/stats`, профіль «до», плани «до» |
| `6a24988` | індекс `ix_attempts_card_answered`, міграція `b75f37dbd03d` |
| `d675739` | курсор на журналі спроб |
| `cc472d9` | кеш статистики в Redis |
| `60b993a` | генерація карток у черзі (202, `/jobs/{id}`, робітник) |
| `231b315` | рев'ю: колоду видалено під час генерації |
| `f03d3db` | заголовок `X-Elapsed-ms` за методичкою (значення таке саме, як `X-Process-Time`), перевірка в тесті |

## 2. Обсяг даних

[scripts/seed.py](../../scripts/seed.py) — SQL `generate_series` (100 тис. рядків вставляються за ~12 с;
бібліотека генерації даних не знадобилась). Дати спроб і колод — випадкові за останні три роки. Розподіл
навмисно нерівний: два активні користувачі мають 60 000 і 20 000 спроб, решта 300 — по 100
([seed.txt](evidence/seed.txt)):

```text
$ uv run python -m scripts.seed
users=316 decks=710 cards=10024 attempts=110001
найактивніші: seed-ann@example.com=60000, seed-bob@example.com=20000, seed-user-127@example.com=100
вхід: seed-ann@example.com, seed-bob@example.com, пароль <випадковий, лише на екрані>

$ psql -c "select 'attempts' t, count(*), min(answered_at)::date, max(answered_at)::date from attempts union all select 'decks', count(*), min(created_at)::date, max(created_at)::date from decks union all select 'cards', count(*), null, null from cards union all select 'users', count(*), null, null from users"
    t     | count  |    min     |    max     
----------+--------+------------+------------
 attempts | 110001 | 2023-12-17 | 2026-12-16
 decks    |    710 | 2023-12-18 | 2026-12-16
 cards    |  10024 |            | 
 users    |    316 |            | 
(4 rows)

$ psql -c "select width_bucket(n, array[1,10,100,1000,10000]) bucket, count(*) users, min(n), max(n) from (select user_id, count(*) n from attempts group by user_id) s group by 1 order by 1"   # розподіл спроб за користувачем
 bucket | users |  min  |  max  
--------+-------+-------+-------
      1 |     1 |     1 |     1
      3 |   300 |   100 |   100
      5 |     2 | 20000 | 60000
(3 rows)
```

«Нуль» — набір тестів ЛР8 до змін: `196 passed` ([pytest_before.txt](evidence/pytest_before.txt)).

## 3. Інструменти профілю

- `X-SQL-Count`: подія `before_cursor_execute` на класі `Engine` збільшує лічильник поточного запиту
  ([app/core/db.py](../../app/core/db.py)). Лічильник лежить у `ContextVar`, а не в глобальній змінній:
  три паралельні запити дали `x-sql-count: 3` кожен. Значення — список `[0]`, а не число: `call_next`
  виконує застосунок в окремій задачі, і змінений там `int` не повернувся б у проміжний обробник.
- Час у мілісекундах: заголовки `X-Elapsed-ms` (його називає методичка) і `X-Process-Time` (з ЛР1) ставить той самий
  проміжний обробник з одним значенням (у старих виводах нижче час читається з `X-Process-Time`, це те саме число).
- [scripts/bench.py](../../scripts/bench.py): вхід, прогрівний запит, 200 послідовних запитів, p50, p95,
  середнє й набір значень `X-SQL-Count`.

## 4. Профіль «до» і діагнози

Користувач `seed-ann` (60 тис. спроб), 200 запитів на маршрут
([profile_before.txt](evidence/profile_before.txt)):

```text
$ uv run python -m scripts.bench --path '/api/v1/stats' --n 200 --user seed-ann@example.com --password <seed>
GET /api/v1/stats  n=200  коди=[200]
  p50=74.5 мс  p95=96.4 мс  середнє=76.8 мс
  SQL на запит: [2]
$ uv run python -m scripts.bench --path '/api/v1/attempts?card_id=7270&limit=20' --n 200 --user seed-ann@example.com --password <seed>
GET /api/v1/attempts?card_id=7270&limit=20  n=200  коди=[200]
  p50=32.9 мс  p95=37.5 мс  середнє=33.5 мс
  SQL на запит: [3]
$ uv run python -m scripts.bench --path '/api/v1/attempts?limit=20&offset=0' --n 200 --user seed-ann@example.com --password <seed>
GET /api/v1/attempts?limit=20&offset=0  n=200  коди=[200]
  p50=19.0 мс  p95=23.4 мс  середнє=19.6 мс
  SQL на запит: [3]
$ uv run python -m scripts.bench --path '/api/v1/attempts?limit=20&offset=10000' --n 200 --user seed-ann@example.com --password <seed>
GET /api/v1/attempts?limit=20&offset=10000  n=200  коди=[200]
  p50=25.4 мс  p95=31.6 мс  середнє=26.0 мс
  SQL на запит: [3]
```

| Маршрут | p95 | SQL | Розклад | Діагноз і число-підстава |
|---|---|---|---|---|
| `GET /api/v1/stats` | 96.4 мс | 2 | база 62–64 мс, серіалізація 0.2–0.5 мс, 60 рядків | **важкий агрегат**: запитів мало, база чесно групує 58–60 тис. рядків → кеш |
| `GET /api/v1/attempts?card_id=…` | 37.5 мс | 3 | — | **відсутній індекс**: Seq Scan, повернуто 20 рядків, відкинуто фільтром 108 981 → індекс |
| `GET /api/v1/attempts?offset=10000` | 31.6 мс (`offset=0` — 23.4 мс) | 3 | — | **глибока сторінка**: час росте з номером сторінки → курсор |
| `DELETE /api/v1/decks/{id}` (одна колода, 50 карток, 1000 спроб) | 540.7 мс | 2 | — | **відсутній індекс** під каскад `cards → attempts` за `card_id` (той самий план, що й вище) |

Розклад `/stats` знято тимчасовими мітками `perf_counter` у тілі маршруту (вибірка обгорнута в `list(...)`).
У коміт вони не потрапили: `TIMING stats db=64.1 ser=0.2 n=60`, `db=61.9 ser=0.2`, `db=62.8 ser=0.5`. N+1 ніде
немає: усі маршрути роблять 2–3 запити (агрегат із ЛР4).

## 5. Індекс

Запит журналу за карткою — `WHERE user_id = :u AND card_id = :c ORDER BY answered_at DESC, id DESC LIMIT 20` —
і каскад при видаленні картки чи колоди (`DELETE FROM attempts WHERE card_id = :c`). Індекс оголошено в
моделі ([app/models/attempt.py](../../app/models/attempt.py)): рівність `card_id` першою, далі порядок
журналу — `Index("ix_attempts_card_answered", "card_id", "answered_at", "id")`. Міграція **`b75f37dbd03d`
«attempts by card index»** згенерована й накочена, руками в psql нічого не створювалось.

До ([explain_before.txt](evidence/explain_before.txt)):

```text
# ДО індексу (журнал спроб із фільтром за карткою; каскад при видаленні картки/колоди)
$ psql -c "EXPLAIN ANALYZE SELECT * FROM attempts WHERE user_id = 369 AND card_id = 7270 ORDER BY answered_at DESC, id DESC LIMIT 20;"
                                                     QUERY PLAN                                                      
---------------------------------------------------------------------------------------------------------------------
 Limit  (cost=2724.09..2724.11 rows=6 width=243) (actual time=11.808..11.816 rows=20 loops=1)
   ->  Sort  (cost=2724.09..2724.11 rows=6 width=243) (actual time=11.806..11.811 rows=20 loops=1)
         Sort Key: answered_at DESC, id DESC
         Sort Method: quicksort  Memory: 26kB
         ->  Seq Scan on attempts  (cost=0.00..2724.01 rows=6 width=243) (actual time=0.275..11.757 rows=20 loops=1)
               Filter: ((user_id = 369) AND (card_id = 7270))
               Rows Removed by Filter: 108981
 Planning Time: 0.808 ms
 Execution Time: 11.852 ms
(9 rows)

$ psql -c "BEGIN; EXPLAIN ANALYZE DELETE FROM attempts WHERE card_id = 7270; ROLLBACK;"
BEGIN
                                                  QUERY PLAN                                                  
--------------------------------------------------------------------------------------------------------------
 Delete on attempts  (cost=0.00..2449.01 rows=0 width=0) (actual time=10.656..10.658 rows=0 loops=1)
   ->  Seq Scan on attempts  (cost=0.00..2449.01 rows=12 width=6) (actual time=0.277..10.397 rows=20 loops=1)
         Filter: (card_id = 7270)
         Rows Removed by Filter: 108981
 Planning Time: 0.433 ms
 Execution Time: 10.785 ms
(6 rows)

ROLLBACK
```

Після ([explain_after.txt](evidence/explain_after.txt)):

```text
# ПІСЛЯ міграції b75f37dbd03d (ix_attempts_card_answered)
$ uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade e434bedad223 -> b75f37dbd03d, attempts by card index
$ psql -c "EXPLAIN ANALYZE SELECT * FROM attempts WHERE user_id = 369 AND card_id = 7270 ORDER BY answered_at DESC, id DESC LIMIT 20;"
                                                                      QUERY PLAN                                                                      
------------------------------------------------------------------------------------------------------------------------------------------------------
 Limit  (cost=0.42..32.69 rows=6 width=62) (actual time=0.084..0.282 rows=20 loops=1)
   ->  Index Scan Backward using ix_attempts_card_answered on attempts  (cost=0.42..32.69 rows=6 width=62) (actual time=0.082..0.277 rows=20 loops=1)
         Index Cond: (card_id = 7270)
         Filter: (user_id = 369)
 Planning Time: 0.906 ms
 Execution Time: 0.329 ms
(6 rows)

$ psql -c "BEGIN; EXPLAIN ANALYZE DELETE FROM attempts WHERE card_id = 7270; ROLLBACK;"
BEGIN
                                                                 QUERY PLAN                                                                  
---------------------------------------------------------------------------------------------------------------------------------------------
 Delete on attempts  (cost=0.42..32.66 rows=0 width=0) (actual time=0.467..0.468 rows=0 loops=1)
   ->  Index Scan using ix_attempts_card_answered on attempts  (cost=0.42..32.66 rows=11 width=6) (actual time=0.035..0.215 rows=20 loops=1)
         Index Cond: (card_id = 7270)
 Planning Time: 0.511 ms
 Execution Time: 0.595 ms
(5 rows)

ROLLBACK

$ uv run python -m scripts.bench --path '/api/v1/attempts?card_id=7270&limit=20' --n 200 ...   # після індексу
GET /api/v1/attempts?card_id=7270&limit=20  n=200  коди=[200]
  p50=13.1 мс  p95=17.0 мс  середнє=13.6 мс
  SQL на запит: [3]
$ psql -c "select indexrelname, idx_scan from pg_stat_user_indexes where indexrelname = 'ix_attempts_card_answered'"
       indexrelname        | idx_scan 
---------------------------+----------
 ix_attempts_card_answered |      392
(1 row)


# DELETE /api/v1/decks/{id} колоди seed-ann (50 карток, 1000 спроб; каскад cards -> attempts за card_id)
до індексу:    DELETE /api/v1/decks/489  -> 204, x-process-time: 540.7, x-sql-count: 2
після індексу: DELETE /api/v1/decks/488  -> 204, x-process-time: 36.8,  x-sql-count: 2
```

| | До | Після |
|---|---|---|
| Журнал за карткою, план | **Seq Scan**, Rows Removed by Filter **108 981**, Sort, **11.852 ms** | **Index Scan Backward using ix_attempts_card_answered**, без Sort, **0.329 ms** |
| Каскад `DELETE FROM attempts WHERE card_id` | Seq Scan, **10.785 ms** на картку | Index Scan, **0.595 ms** |
| `DELETE /api/v1/decks/{id}` | 540.7 мс | 36.8 мс |
| p95 `GET /api/v1/attempts?card_id=…` | 37.5 мс | 17.0 мс |
| `idx_scan` у `pg_stat_user_indexes` | — | 392 |

## 6. Курсорна пагінація

Журнал спроб `GET /api/v1/attempts`. Ключ курсора — кортеж **`(answered_at, id)`**: умова
`(answered_at, id) < (:t, :i)`, `ORDER BY answered_at DESC, id DESC`, індекс
**`ix_attempts_user_answered (user_id, answered_at, id)`** (ЛР4) — ті самі колонки в тому самому порядку.
Курсор — base64 від `answered_at|id`. Зміна сумісна: новий необов'язковий параметр `cursor` і поле
`next_cursor` у конверті колекцій (`null` — кінець; поза журналом спроб завжди `null`). Тест несумісності
й тест дрейфу це підтвердили, схема `Page_AttemptPublic_` не перейменовувалась.

Чотири виміри (200 запитів кожен, [pagination.txt](evidence/pagination.txt)):

| | Зсув | Курсор |
|---|---|---|
| Перша сторінка | p50 21.6 / p95 27.4 мс | (та сама сторінка — `cursor` не передається) |
| Глибока сторінка, позиція 10 000 | p50 25.7 / **p95 30.8 мс** | p50 20.9 / **p95 24.1 мс** |
| Позиція 57 900 | 422 — зсув обмежено 10 000 з ЛР3 | p50 21.7 / **p95 24.9 мс** |
| Та сама позиція 57 900 у базі (`EXPLAIN ANALYZE`) | Index Scan по **57 920** рядках, **33.613 ms** | Index Scan по **20** рядках, **0.218 ms** |

Тест `test_cursor_walk_returns_every_attempt_once` проходить журнал курсором, доки `next_cursor` не `null`,
і порівнює множину id з `count(*)`. Тест іде в одній транзакції, тож у всіх 45 спроб **однаковий**
`answered_at`: ключ тримається лише на `id`. Навмисна поломка (ключ лише `answered_at`) дає
`assert 10 == 45` ([cursor_break.txt](evidence/cursor_break.txt)): решта рядків з тим самим часом губиться
назавжди.

## 7. Кеш статистики

| Параметр | Значення |
|---|---|
| Маршрут | `GET /api/v1/stats` — агрегат журналу спроб поточного користувача |
| Ключ | `stats:v1:{user_id}` — версія формату й ідентифікатор користувача (статистика персональна) |
| TTL | 60 с + випадкові 0–10 с (`redis-cli ttl` → 58 через кілька секунд після запису, не −1) |
| Знецінення | `DELETE` ключа в сервісах запису: `AttemptService.create` (нова відповідь), `DeckService.delete`, `CardService.delete` ([app/repositories/cache.py](../../app/repositories/cache.py)) |
| Лічильники | `cache:stats:hits` / `cache:stats:misses` у Redis |
| Частка влучань | **200 з 201 (99.5 %)** у прогоні bench |
| Недоступний Redis | попередження в журнал і відповідь із бази: кеш — оптимізація, а не залежність |

**Допустима несвіжість:** статистика навчання — це підсумок для учня («скільки відповідей і яка точність
по колоді»). Перейменована колода може хвилину показуватись під старою назвою, а модераторське видалення
може хвилину лишатись у підсумку: на навчання це не впливає. Нова відповідь самого користувача скидає
ключ одразу, бо саме її учень очікує побачити.

```text
# GET /api/v1/stats для seed-ann (58 тис. спроб), кеш Redis; до кешу — profile_before.txt: p50=74.5 p95=96.4 мс, SQL=2
$ uv run python -m scripts.bench --path /api/v1/stats --n 200 ...
GET /api/v1/stats  n=200  коди=[200]
  p50=11.8 мс  p95=14.2 мс  середнє=12.0 мс
  SQL на запит: [1]
$ docker compose exec redis redis-cli mget cache:stats:hits cache:stats:misses
200
1
$ docker compose exec redis redis-cli ttl stats:v1:369
58
# запис скидає ключ: нова відповідь, потім читання
POST /api/v1/attempts -> 201
$ redis-cli exists stats:v1:369   # після запису
0
x-process-time: 67.1 x-sql-count: 2 
x-process-time: 13.9 x-sql-count: 1
```

| | Без кешу | З кешем |
|---|---|---|
| p50 / p95 | 74.5 / 96.4 мс | 11.8 / 14.2 мс |
| SQL на запит | 2 | 1 (лише користувач із токена) |

Тести: `test_stats_cached_then_invalidated_by_new_answer` перевіряє кешоване значення, менший
`X-SQL-Count`, TTL у межах 60–70 і нове значення після запису. `test_stats_are_personal` показує, що bob не
бачить статистики ann. Поломка «прибрати `cache.drop`» дає `assert (1, 1.0) == (2, 0.5)`
([cache_break.txt](evidence/cache_break.txt)).

## 8. Довга операція в черзі: генерація карток

**Контракт:**

| | |
|---|---|
| Запуск | `POST /api/v1/decks/{deck_id}/generations`, тіло `{"text": "..."}`, заголовок `Idempotency-Key: <UUID>` (обов'язковий) |
| Відповідь | **202 Accepted**, `Location: /api/v1/jobs/{id}`, тіло — задача в стані `queued` (обробник — 33 мс) |
| Стан | `GET /api/v1/jobs/{id}`: `queued` → `running` → `done` (`result: {created, card_ids}`) або `failed` (`error`); чужа задача — 404 |
| Робітник | окремий процес `uv run dramatiq app.worker --processes 1 --threads 2` (`make worker`; у `make run` — фоном), брокер Redis |
| Ключ ідемпотентності | приходить від клієнта в `Idempotency-Key` і стає **первинним ключем `jobs.id`** |
| Унікальне обмеження | `pk_jobs`; вставка `INSERT … ON CONFLICT (id) DO NOTHING RETURNING` — паралельний POST з тим самим ключем чекає на індексі й не вставляє другого рядка; той самий ключ з іншим тілом чи колодою — 409 |
| Генерація | `parse_cards`: кожен рядок «питання — відповідь» (або «питання: відповідь») стає карткою, до 50 карток; без жодної пари — `failed` |

Порядок в обробнику: перевірка даних і прав → рядок задачі → COMMIT (у `get_session`) → відповідь 202 →
відправлення повідомлення фоновою задачею FastAPI. `BackgroundTasks` виконуються після відповіді, тобто
після COMMIT, тож робітник не може шукати рядок, якого ще немає.

У робітнику ([app/services/jobs.py](../../app/services/jobs.py)):

- перша дія — блокування рядка й перевірка стану: `done` чи `failed` означає вихід, повторна доставка
  нічого не робить;
- картки вставляються з `ON CONFLICT DO NOTHING` за `(deck_id, front)` і списують місця одним UPDATE, разом
  із позначкою `done` в одній транзакції;
- тимчасові збої (база недоступна під час запису карток) повторюються брокером із паузами 1–30 с,
  після 3 спроб задача стає `failed` з текстом;
- постійні (матеріал без пар, немає місць у колоді) одразу дають `failed`.

Протокол ([jobs.txt](evidence/jobs.txt)), знято після перейменування маршруту на `/generations` (дієслово в шляху — типова помилка ЛР3):

```text
$ POST http://localhost:8000/api/v1/decks/1112/generations  Idempotency-Key: c3118435-b768-4aa3-93c2-3431d958d69e  (3 рядки)
202 /api/v1/jobs/c3118435-b768-4aa3-93c2-3431d958d69e
{
    "id": "c3118435-b768-4aa3-93c2-3431d958d69e",
    "deck_id": 1112,
    "state": "queued",
    "attempts": 0,
    "result": null,
    "error": null,
    "created_at": "2026-12-16T20:50:10.329589Z",
    "finished_at": null
}
$ той самий запит ще раз
202 state=done
$ GET /jobs/c3118435-b768-4aa3-93c2-3431d958d69e  # через 3 с
200 
{
    "id": "c3118435-b768-4aa3-93c2-3431d958d69e",
    "deck_id": 1112,
    "state": "done",
    "attempts": 1,
    "result": {
        "created": 3,
        "card_ids": [
            17277,
            17278,
            17279
        ]
    },
    "error": null,
    "created_at": "2026-12-16T20:50:10.329589Z",
    "finished_at": "2026-12-16T20:50:11.058635Z"
}
$ select count(*) from jobs where id = 'c3118435-b768-4aa3-93c2-3431d958d69e'
1
$ POST «просто текст без пар», потім GET /jobs/1ecf60b9-3321-42b0-b9e5-cd00b1032a7f
200 
{
    "id": "1ecf60b9-3321-42b0-b9e5-cd00b1032a7f",
    "deck_id": 1112,
    "state": "failed",
    "attempts": 1,
    "result": null,
    "error": "у матеріалі не знайдено пар «питання — відповідь»",
    "created_at": "2026-12-16T20:50:20.066113Z",
    "finished_at": "2026-12-16T20:50:20.557406Z"
}
# робітника зупинено
$ POST http://localhost:8000/api/v1/decks/1112/generations  Idempotency-Key: 5fb4dd11-3567-4576-84f8-102df5cefd7d
202
$ GET /jobs/5fb4dd11-3567-4576-84f8-102df5cefd7d  # через 5 с без робітника
queued
$ redis-cli llen dramatiq:default
1
$ робітник запущено; GET /jobs/5fb4dd11-3567-4576-84f8-102df5cefd7d  # через 10 с
done 1 {'created': 1, 'card_ids': [17280]}
```

Без робітника задача лишається `queued`, а повідомлення лежить у брокері (`llen dramatiq:default` = 1);
після запуску робітника вона стає `done`. Під час цієї перевірки з'ясувалось, що на Windows Dramatiq
запускає дочірні процеси `multiprocessing.spawn`, у командному рядку яких немає слова «dramatiq». Зупинка
лише `dramatiq.exe` лишила їх живими, і вони тихо виконували задачі. Перші дві спроби перевірки з цієї
причини показали `done` і в звіт не потрапили.

Відомий борг: якщо Redis недоступний саме в момент фонової відправки, задача лишиться `queued`. Ліки —
періодичний підмітальник старих `queued`; у цій роботі його немає.

## 9. Тести

```text
$ uv run pytest -q   # після змін ЛР9
210 passed, 1 warning in 20.85s

$ uv run pytest -v tests/e2e/test_cache.py tests/e2e/test_cursor.py tests/e2e/test_jobs.py tests/db/test_job_run.py
tests/e2e/test_cache.py::test_stats_cached_then_invalidated_by_new_answer PASSED
tests/e2e/test_cache.py::test_stats_are_personal PASSED
tests/e2e/test_cache.py::test_stats_invalidated_by_deck_rename PASSED
tests/e2e/test_cursor.py::test_cursor_walk_returns_every_attempt_once PASSED
tests/e2e/test_cursor.py::test_bad_cursor_and_cursor_with_offset_are_422 PASSED
tests/e2e/test_jobs.py::test_generate_is_accepted_with_location PASSED
tests/e2e/test_jobs.py::test_same_key_gives_one_job_and_one_message PASSED
tests/e2e/test_jobs.py::test_key_must_be_uuid PASSED
tests/db/test_job_run.py::test_rerun_of_done_job_creates_nothing PASSED
tests/db/test_job_run.py::test_parse_cards_takes_only_question_answer_lines PASSED
tests/db/test_job_run.py::test_bad_material_fails_with_text PASSED
tests/db/test_job_run.py::test_transient_error_retries_then_fails PASSED
tests/db/test_job_run.py::test_deck_deleted_during_generation PASSED
============================= 13 passed in 3.67s ==============================
```

До змін — 196, після — 210. Той самий набір ЛР8 зелений без правок логіки. Змінилось лише очікування
конверта колекції (`next_cursor: null` — сумісне поле) і перелік схем із прикладами (`GenerateIn`).
Нові тести:

- знецінення кешу — `test_cache.py` (нова відповідь і перейменування колоди);
- прохід курсором без дублів — `test_cursor.py`;
- повторний запуск задачі без дублювання — `test_rerun_of_done_job_creates_nothing`;
- контракт 202 / ідемпотентність POST — `test_jobs.py`;
- `failed` і повтори — `test_job_run.py`.

## 10. Висновок

**Найбільший виграш на одиницю часу дав індекс.** Один рядок у `__table_args__` і автоматично згенерована
міграція прибрали Seq Scan у двох місцях одразу. Журнал за карткою: 11.9 → 0.33 мс у базі, p95 37.5 →
17.0 мс. Каскадне видалення колоди: 541 → 37 мс. Причому друге місце знайшов не профіль маршрутів, а
`EXPLAIN` того самого фільтра: зовнішній ключ `attempts.card_id` з ЛР4 був без індексу, і кожне видалення
картки читало всю таблицю спроб. Кеш дав найбільше відносне прискорення (p95 96 → 14 мс), але коштував
шару в Redis, знецінення в трьох сервісах, ізоляції тестів (FLUSHDB) і рішення про допустиму несвіжість.

**Майже марною на рівні API виявилась курсорна пагінація.** У базі різниця величезна: на глибині 57 900
зсув читає 57 920 рядків за 33.6 мс, курсор — 20 рядків за 0.22 мс. Але API обмежує зсув 10 000 ще з ЛР3,
тож на найглибшій доступній сторінці p95 змінився лише з 30.8 до 24.1 мс. Решту часу запиту забирають
`count(*)` для `total` і токен, однакові для обох способів. Справжня цінність курсора тут не швидкість, а
доступ до журналу глибше за 10 000 і стабільність сторінок при нових спробах. Наступний вимірюваний крок —
не курсор, а `total`: його варто рахувати лише на першій сторінці.

## 11. Свіжий прогін на чистій базі

Усе піднято заново на окремих портах (PostgreSQL 5459, Redis 6399, сервіс 8009): `alembic upgrade head`,
`scripts.seed` (110 000 спроб, 302 користувачі), сервіс і робітник. Файли: [fresh_run.txt](evidence/fresh_run.txt),
[fresh_protocol.txt](evidence/fresh_protocol.txt), [fresh_explain.txt](evidence/fresh_explain.txt),
[pytest_fresh.txt](evidence/pytest_fresh.txt).

- Кеш: `/stats` після `flushall` — перший запит `x-sql-count: 2`, 150.0 мс; другий — `x-sql-count: 1`, 11.1 мс;
  у bench 200 влучань і 1 промах, `ttl` = 63.
- Журнал за карткою з індексом: `Index Scan Backward using ix_attempts_card_answered`, 0.226 ms. Той самий запит
  без індексу (`BEGIN; DROP INDEX …; ROLLBACK`): 12.214 ms, `Rows Removed by Filter: 59980`. Застереження: на цій
  базі без індексу планувальник узяв Bitmap Heap Scan по `uq_attempts_user_key` (фільтр за користувачем),
  а не Seq Scan; повний Seq Scan із 108 981 відкинутим рядком — у розд. 5.
- Черга: чотири паралельні POST з одним ключем — чотири відповіді 202, один рядок у `jobs`, три картки;
  інше тіло з тим самим ключем — 409; чужа задача — 404; матеріал без пар — `failed` з текстом.
- Абсолютні мс у `fresh_run.txt` вищі, ніж у розд. 4–7, бо машина була навантажена іншими процесами
  (p95 `offset=0` 46 мс проти 23 мс раніше); порівнювати слід пари з одного прогону.
- `pytest -q`: 243 passed (210 тестів ЛР9 + тести, що прийшли зі злиттям гілок).

## Скріншоти

Термінальні знімки зроблено з файлів `evidence/`, знімки Swagger UI (`/docs`) — з живого сервісу на 8009
(токен у знімках замінено на `<token>`).

| Знімок | Що доводить |
|---|---|
| ![seed](screenshots/seed.png) | обсяг даних і нерівний розподіл (розд. 2) |
| ![pytest до](screenshots/pytest_before.png) | «нуль»: тести ЛР8 зелені до змін |
| ![профіль до](screenshots/profile_before.png) | профіль «до»: p50/p95 і SQL на запит |
| ![explain до](screenshots/explain_before.png) | план до індексу: Seq Scan, Rows Removed by Filter 108 981 |
| ![explain після](screenshots/explain_after.png) | план після: Index Scan, міграція `b75f37dbd03d`, `idx_scan`, видалення колоди 541 → 37 мс |
| ![свіжий explain](screenshots/fresh_explain.png) | повторення на новій базі: з індексом і без; курсор між сторінками |
| ![пагінація](screenshots/pagination.png) | чотири виміри зсув/курсор |
| ![поломка курсора](screenshots/cursor_break.png) | ключ без `id` губить рядки (`10 == 45`) |
| ![кеш](screenshots/cache.png) | p95 96 → 14 мс, TTL, влучання, знецінення записом |
| ![поломка кешу](screenshots/cache_break.png) | без `cache.drop` тест падає |
| ![jobs](screenshots/jobs.png) | 202, Location, стани, ідемпотентність, без робітника `queued` |
| ![свіжий протокол](screenshots/fresh_protocol.png) | заголовки `X-Elapsed-ms`/`X-SQL-Count`, паралельні POST з одним ключем, 404, 409, `failed` |
| ![свіжий прогін](screenshots/fresh_run.png) | bench на чистій базі, лічильники Redis, `idx_scan` |
| ![pytest до змін](screenshots/pytest_after.png) | 210 passed після змін ЛР9 |
| ![pytest свіжий](screenshots/pytest_fresh.png) | 243 passed і 13 тестів ЛР9 за іменами |
| ![swagger](screenshots/swagger_docs.png) | `/docs`: усі маршрути, зокрема generations, jobs, stats |
| ![stats](screenshots/swagger_stats.png) | `/stats`: 200, `x-sql-count: 1`, `x-elapsed-ms` |
| ![attempts](screenshots/swagger_attempts_first.png) | журнал спроб: параметр `cursor`, `next_cursor`, `limit` 1..100 |
| ![202](screenshots/swagger_generation_202.png) | POST generations: 202, `location`, стан `queued` |
| ![job](screenshots/swagger_job_done.png) | GET jobs: стан `done`, `card_ids` |

**Робітник у docker-compose: сервіс `worker` запущено, `Worker process is ready for action`**

![worker compose](screenshots/worker_compose.png)
