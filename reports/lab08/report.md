# Звіт до ЛР8. Тести, що ловлять регресії

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 8. Каркас тестів, критичний шлях, межі, права, зовнішня межа, покриття
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Гілка: `lab-08` (у методичці — `lab-08-tests`). Запит на злиття: _після публікації репозиторію_.
- Запуск тестів: `make test` (піднімає базу, накочує міграції, `pytest --cov`); окремо — `uv run pytest -q`.

## 0. Мета, умови й технології

**Мета.** Покрити критичний шлях власного сервісу тестами, які ловлять справжні регресії, а не підтверджують
самі себе: критерій корисності тесту — він червоніє, коли код неправильний. Це перевіряється двома діями:
написати тест, потім зіпсувати рядок, який він охороняє, і побачити червоний звіт.

**Що було на вході й на виході.** На вході — функціонально завершений сервіс (моделі з міграціями, токени
й права, єдиний формат помилки problem+json, друга версія колод, OpenAPI зі прикладами), але з ручною
перевіркою через Swagger UI. На виході — підсистема перевірки: окрема тестова база, `tests/conftest.py` із
трьома фікстурами (`engine`, `session` = `db`, `client`) та фабриками, поділ на `tests/unit`, `tests/e2e`,
`tests/db`, список критичного шляху `tests/CRITICAL.md`, зовнішня межа (словник) з підміною й збійним
варіантом, тест міграцій, звіт покриття по гілках із `fail_under`, експеримент із зіпсованими рядками.
Шляхи маршрутів не змінювались; дефекти, які показали тести, описано в розділі 11.

**Технології.** Python 3.14 (у проєкті вимога 3.12+), uv, FastAPI, SQLAlchemy 2.x (async, asyncpg), Alembic,
PostgreSQL 17 у docker, pytest, pytest-asyncio (`asyncio_mode = "auto"`), pytest-cov (`--cov-branch`),
pytest-randomly, respx, httpx (`AsyncClient` + `ASGITransport`), ruff, mypy.

**Умови методички й де вони виконані** (останній повний прогін: `238 passed`, докази — у розділах нижче,
у `evidence/` і в розділі «Скріншоти»):

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1: dev-залежності через `uv add --dev` (pytest, pytest-asyncio, pytest-cov, pytest-randomly, respx) | так | `pyproject.toml`, [config.txt](evidence/config.txt) |
| Крок 1: дві окремі бази для набору й міграцій (`flashcards_test`, `flashcards_migr_test`) | так, створюються самі фікстурами; `psql -l` показує обидві | розд. 3, [isolation_runs.txt](evidence/isolation_runs.txt) (кінець) |
| Крок 1: `asyncio_mode = "auto"`, `testpaths = ["tests"]`, параметри покриття; `assert False` справді падає | так | [config.txt](evidence/config.txt), [async_mode.txt](evidence/async_mode.txt) |
| Крок 2: `conftest.py` з `engine` (session), `db`, `client`; перевірка DSN на `_test`; `bind=conn` + `create_savepoint`; `dependency_overrides` | так (з застереженням: у мене `session` = `db`, плюс `schema`, що накочує міграції) | розд. 3 |
| Крок 2: два тести ізоляції (`id == 1`), поодинці, у випадковому порядку, `count(*) = 0` після прогону | так | розд. 4, [isolation_runs.txt](evidence/isolation_runs.txt) |
| Крок 3: `tests/CRITICAL.md` з обґрунтуванням, фабрики з типовими значеннями | так (`make_deck`, `make_card`) | розд. 2, 3 |
| Крок 4: ≥ 8 наскрізних тестів критичного шляху з чотирма групами тверджень; видалення двічі; створення через `Location` | так: 5 у `test_critical.py`, 2 у `tests/db/test_race.py`, 1 на межу транзакції (разом 8, і ще refresh та ідемпотентність) | розд. 5, [critical_v.txt](evidence/critical_v.txt) |
| Крок 4: прибрана `response_model` / прибраний commit червонять саме свої тести | так | розд. 9, поломки 3 і 4 |
| Крок 5: межі парами з обох країв, `ids`; 409, 404, 422 з полями формату помилки; зламане тіло | так: 26 випадків у `test_bounds.py` | розд. 6, [bounds_v.txt](evidence/bounds_v.txt) |
| Крок 5: `>=` → `>` на нижній межі червонить рівно випадок «мінімум» | застереження: експеримент зроблено на правилі `new_per_day <= daily_goal` (там пара «дорівнює цілі») | розд. 9, поломка 1 |
| Крок 6: матриця прав: анонім / власник / сторонній / працівник на кожен маршрут з id | так: 15 маршрутів × 4 ролі = 60 випадків | розд. 7, [access_v.txt](evidence/access_v.txt) |
| Крок 6: прибрана умова власника червонить випадки стороннього | так, зі звіту видно маршрути | розд. 9, поломка 2 |
| Крок 7: зовнішня межа протоколом, дві підміни (успіх, `ReadTimeout`), respx; 503 + `Retry-After`, тіло — формат помилки | так: словник `Dictionary` | розд. 8, [dictionary_v.txt](evidence/dictionary_v.txt) |
| Крок 7: respx на неправильній адресі падає з «not mocked» | так | [respx_wrong.txt](evidence/respx_wrong.txt) |
| Крок 8: тест міграцій з маркером (`upgrade` + `alembic check` у `asyncio.to_thread`), падає після поля без міграції | так | [migrations.txt](evidence/migrations.txt), [migrations_v.txt](evidence/migrations_v.txt) |
| Крок 8: `--cov-branch`, два числа, гілки нижче за рядки, 2–3 свідомо непокриті місця, `--cov-fail-under` у `pyproject.toml` | так: рядки 97.6 %, гілки 93.9 %, `fail_under = 95` | розд. 10, [coverage_fresh.txt](evidence/coverage_fresh.txt) |
| Індивідуальне: ≥ 15 тестів | так: 238 | [pytest_levels.txt](evidence/pytest_levels.txt) |
| Індивідуальне: ≥ 6 наскрізних на критичний шлях | так: 5 у `test_critical.py`, refresh-токен у `test_auth.py`, ідемпотентність у `test_idempotency.py`, межа транзакції й гонки в `tests/db` | розд. 2, 5 |
| Індивідуальне: ≥ 4 параметризовані пари меж | так: 6 полів по 4 значення + правило цілі | розд. 6 |
| Індивідуальне: ≥ 3 перехресні на права | так: 60 випадків матриці + `test_cross.py` | розд. 7 |
| Індивідуальне: 1 на таймаут межі | так: `test_dictionary_timeout_is_503` та respx-варіант | розд. 8 |
| Індивідуальне: 1 на міграції з `alembic check` | так | розд. 10 і [migrations_v.txt](evidence/migrations_v.txt) |
| Індивідуальне: експеримент із трьома зіпсованими рядками | так: чотири, кожен червонить набір | розд. 9, [experiment_fresh.txt](evidence/experiment_fresh.txt) |
| Звіт покриття по гілках з переліком свідомо непокритих місць | так, з чесним переліком прогалин | розд. 10 |
| Типова помилка: рушій на `settings.database_url` | ні, `TEST_DATABASE_URL` + `assert ... endswith("_test")` | розд. 3 |
| Гілка lab-08-tests і злиття | гілка названа `lab-08`; злиття — після захисту | шапка |

**Питання вхідного контролю** (короткі відповіді; повніше — у `reports/lab08-explain.md` і чеклісті):

1. Тест корисний, якщо червоніє на неправильному коді. Дві дії: зіпсувати рядок, який він охороняє, і
   побачити червоний звіт; повернути рядок і побачити зелений.
2. Прямий виклик обробника повертає ORM-об'єкт до серіалізації; поля відфільтровує схема відповіді
   (`response_model`) на рівні FastAPI, тому лише запит через `ASGITransport` бачить витік.
3. SQLite інакше поводиться з часовими поясами (`timestamptz`), не має ряду можливостей Postgres
   (функціональні унікальні індекси, `ON CONFLICT ... RETURNING` у тій самій формі, `now()` як час
   транзакції); діалектні розбіжності сховали б дефекти SQL.
4. `create_savepoint` робить так, що `commit` у коді застосунку закриває лише SAVEPOINT, а не зовнішню
   транзакцію; без нього перший `commit` у маршруті зафіксує дані на диску, відкочувати нічого, і другий
   тест падає на `id == 1`.
5. Межа відкату: власний `commit` не доходить до диска, тож інше з'єднання нічого не бачить. На
   перестворенні схеми (власні сесії) живуть гонки двох сесій, справжній COMMIT і міграції (`tests/db`).
6. Чотири значення, бо нуль ловить лише відкидання, а `>=` проти `>` видно тільки на значенні рівно на межі:
   пара «нижче/мінімум» ловить переплутаний знак знизу, пара «максимум/вище» — згори.
7. Покриття рядків не враховує, з якого боку перевірено умову: `if a and b` — один рядок і чотири шляхи.
   `--cov-branch` рахує обидві гілки, тому гілкове покриття нижче за рядкове (тут 93.9 % проти 97.6 %).

## 1. Коміти

| Коміт | Що |
|---|---|
| `ab28c60` | чекліст, залежності; `TEST_DATABASE_URL` з перевіркою `_test`, рушій на прогін, ізоляція відкатом |
| `c93dd86` | поділ на `tests/unit`, `tests/e2e`, `tests/db` |
| `9ac51ab` | `tests/CRITICAL.md`, фабрики, наскрізні тести критичного шляху, тест справжньої межі транзакції |
| `e163453` | межі парами з кожного краю |
| `b9cc368` | матриця прав (28 випадків) |
| `c647ea0` | зовнішня межа (словник), таймаут → 503, respx; API 1.8.0 |
| `f776e55` | тест міграцій, покриття по гілках, `fail_under` |
| `584777d` | експеримент із зіпсованими рядками (`scripts/mutate_check.py`) |
| `3fb45b5` | рев'ю: неочікувана відповідь словника → 503 |

## 2. Критичний шлях

[tests/CRITICAL.md](../../tests/CRITICAL.md):

| Маршрут | Чого коштує помилка | Тест |
|---|---|---|
| `POST /api/v1/decks/{id}/cards` | лічильник `card_slots` розходиться з карткам: ліміт обходиться або місця губляться | `e2e/test_critical.py::test_add_card_takes_slot_and_is_readable`, `db/test_race.py::test_last_slot_goes_to_one_of_two` |
| `DELETE /api/v1/cards/{id}` | місце не повертається в колоду — ліміт вичерпується назавжди | `e2e/test_critical.py::test_delete_card_returns_slot_twice_204` |
| `POST /api/v1/attempts` з `Idempotency-Key` | повтор після обриву зв'язку дублює запис журналу — статистика навчання хибна | `e2e/test_critical.py::test_answer_is_recorded_once`, `db/test_race.py::test_parallel_retry_with_same_key_gets_first_attempt` |
| `DELETE /api/v1/decks/{id}` | залишаються картки й спроби без колоди або видаляється чужа колода | `e2e/test_critical.py::test_delete_deck_cascades_and_repeats_204`, `e2e/test_cross.py` |
| `PATCH /api/v1/decks/{id}` (`archived`) | заархівована колода приймає нові картки й відповіді | `e2e/test_critical.py::test_archive_freezes_deck` |
| `POST /api/v1/auth/refresh` | украдений refresh живе 30 днів поруч із власником | `e2e/test_auth.py::test_refresh_is_single_use_and_reuse_kills_family` |
| `GET/PATCH/DELETE` з id чужого об'єкта | читач бачить чи змінює чужі колоди, картки, спроби | `e2e/test_access.py` (матриця), `e2e/test_cross.py` |

Матрицю доступу доповнено після рев'ю: тепер кожен маршрут з ідентифікатором у шляху (15 маршрутів, разом
з DELETE, PATCH v1, POST карток, `/definition` і `/admin`) перевіряється від аноніма, власника, стороннього й
працівника. Чужий DELETE дає 404 (ЛР5), повтор власного — 204 (ЛР3), і тест переконується, що чужий об'єкт лишився:
`uv run pytest -q tests/e2e/test_access.py` → `60 passed`; увесь набір → `238 passed` (після рев'ю формату помилки).

Тести шляху помилки після рев'ю твердять увесь формат: 409-дубль — код, `content-type`, `type`, `title`,
`detail` і власне поле; 422 — `type`, `title`, `detail`; новий тест на зіпсоване JSON-тіло. Він знайшов
розбіжність: контракт і OpenAPI обіцяли 400 на тіло, що не розбирається, а FastAPI віддає 422 (як і пише
методичка: «зламане тіло 422»). Виправлено документ, а не код: 400 описано лише для порожнього PATCH і битого UTF-8 (хибний JSON — 422).
Увесь набір — `238 passed`.

## 3. Каркас

[tests/conftest.py](../../tests/conftest.py), тестова база **`flashcards_test`**, тести міграцій — на
**`flashcards_migr_test`**. Обидві — у тому самому контейнері PostgreSQL, що й робоча база.

| Фікстура | Область | Що робить |
|---|---|---|
| `schema` | session | створює `flashcards_test`, накочує ланцюг міграцій (не `create_all`), засіває користувачів ann, bob, moderator, admin і дає їм access-токени |
| `engine` | session | один рушій із пулом на весь прогін; цикл подій теж один на сесію (`asyncio_default_test_loop_scope = "session"`) |
| `session` (= `db`) | function | з'єднання → `BEGIN` власноруч → `AsyncSession(bind=conn, join_transaction_mode="create_savepoint")` → після тесту `ROLLBACK` |
| `client` | function | `AsyncClient(ASGITransport(app))`, `dependency_overrides[get_session]` — та сама сесія тесту; транзакція запиту стає SAVEPOINT |
| `make_deck`, `make_card` | function | фабрики з типовими значеннями: тест називає лише поля, що беруть участь у перевірці |

Адреса тестової бази — `TEST_DATABASE_URL`, **не** `settings.database_url`. Поруч стоїть твердження
`assert TEST_URL.database.endswith("_test")`: фікстура на робочій адресі знесла б демонстраційні дані.

**Спосіб ізоляції — відкат зовнішньої транзакції.** Вона коштує мікросекунди, а перестворення схеми — сотні
мілісекунд на тест. Той самий набір зі 127 тестів ішов 15.3 с з рушієм на кожен тест і 9.9 с — з рушієм на прогін; увесь
нинішній набір із 238 тестів — 16–21 с на трьох прогонах (15.9, 16.6, 20.7 с).
Межа підходу: код тесту ніколи не комітить на диск. Тому тести, яким потрібне інше з'єднання (гонки двох
сесій, справжній COMMIT `get_session`, міграції), живуть у `tests/db` з окремими сесіями й прибирають за
собою.

Знахідка каркаса: **послідовності PostgreSQL не відкочуються разом із транзакцією**, тож без додаткового
кроку другий тест отримав би `id == 2`. Фікстура `session` перед транзакцією скидає `setval(..., 1, false)`
для послідовностей колод, карток, спроб і токенів, і кожен тест починає ідентифікатори з 1.

`asyncio_mode = "auto"`: тимчасовий `async def test_...: assert False` справді падає
([async_mode.txt](evidence/async_mode.txt)).

## 4. Незалежність тестів

[tests/e2e/test_isolation.py](../../tests/e2e/test_isolation.py): два тести, кожен створює колоду й чекає
`id == 1` та рівно один рядок у `decks`. Свіжі прогони ([isolation_runs.txt](evidence/isolation_runs.txt)):

```text
$ uv run pytest -q tests/e2e/test_isolation.py
2 passed in 0.48s
$ uv run pytest -q tests/e2e/test_isolation.py -k first
1 passed, 1 deselected in 0.45s
$ uv run pytest -q tests/e2e/test_isolation.py -k second
1 passed, 1 deselected in 0.45s
$ uv run pytest -v tests/e2e/test_isolation.py -p randomly --randomly-seed=7   # випадковий порядок
test_first_deck_is_alone PASSED, test_second_deck_is_alone_too PASSED   -> 2 passed
$ uv run pytest -v tests/e2e/test_isolation.py -p randomly --randomly-seed=1..6 # інший порядок
test_second_deck_is_alone_too PASSED, test_first_deck_is_alone PASSED   -> 2 passed (кожен)
$ uv run pytest -v -p no:randomly <second> <first>                      # зворотний порядок
2 passed
$ docker exec ... psql -U app -d flashcards_test -c "select count(*) from decks"   # після прогонів
 count = 0
```

Увесь набір за замовчуванням іде у випадковому порядку (pytest-randomly). Поділ за рівнями
([pytest_levels.txt](evidence/pytest_levels.txt)):

```text
$ uv run pytest -q
........................................................................ [ 30%]
........................................................................ [ 60%]
........................................................................ [ 90%]
......................                                                   [100%]
238 passed in 19.44s
$ uv run pytest -q tests/unit
...................                                                      [100%]
19 passed in 0.45s
$ uv run pytest -q tests/e2e
........................................................................ [ 33%]
........................................................................ [ 67%]
......................................................................   [100%]
214 passed in 18.46s
$ uv run pytest -q tests/db
.....                                                                    [100%]
5 passed in 1.77s
```

Модульний рівень (`tests/unit`: формат помилки, шари, приклади, еталон специфікації) не чіпає базу й
займає 0.34 с. Перевірки якості ([lint.txt](evidence/lint.txt)): `ruff check .` — `All checks passed!`,
`mypy app tests` — `Success: no issues found in 79 source files`.

## 5. Наскрізні тести критичного шляху

[tests/e2e/test_critical.py](../../tests/e2e/test_critical.py). Кожен тест містить чотири групи тверджень:
код стану, склад полів (`set(body) == CARD`), обіцяний заголовок (`Location`, `Deprecation`) і побічний
результат у базі окремим SQL-запитом через ту саму сесію (лічильник `card_slots`, кількість карток і
спроб, `archived_at`). Видалення перевіряється двічі (204 і 204), а створення — повторним GET за
`Location`.

[tests/db/test_transaction_boundary.py](../../tests/db/test_transaction_boundary.py) перевіряє **справжню**
`get_session`: решта наскрізних тестів її підміняє. Фабрика сесій дивиться в тестову базу, запит іде без
підміни, а рядок шукається іншим з'єднанням. Без цього тесту прибраний COMMIT не помітив би жоден із 228
інших тестів (розділ 9, поломка 3).

## 6. Межі й помилкові випадки

[tests/e2e/test_bounds.py](../../tests/e2e/test_bounds.py) — по два сусідні значення з кожного краю, кожен
випадок окремим рядком звіту (`[нижче]`, `[мінімум]`, `[максимум]`, `[вище]`):

| Поле | Значення |
|---|---|
| `daily_goal` | 0 → 422, 1 → 201, 500 → 201, 501 → 422 |
| `new_per_day` | −1, 0, 100, 101 |
| `title` | `""`, 1, 100, 101 символ |
| `front` | `""`, 1, 300, 301 |
| `response_ms` | −1, 0, 600000, 600001 |
| `password` | 7, 8, 128, 129 символів (422 — з полями `type`, `title`, `status`, `detail`, `errors`) |
| правило `new_per_day ≤ daily_goal` | 20 при цілі 20 → 201, 21 → 422 |

`limit` і `offset` мають такі самі пари в `tests/e2e/test_collection.py` (ЛР3). Помилкові випадки з
форматом problem+json (409 дубль, 404, 422, 400, 401, 403, 405, 503) покриває `tests/e2e/test_errors.py`
(ЛР6–ЛР7).

## 7. Права доступу

[tests/e2e/test_access.py](../../tests/e2e/test_access.py): два `parametrize` (15 маршрутів × 4 ролі) дають
60 випадків з одного тіла тесту. Дані — колода, картка й спроба ann. X, де перевірка ролі не змінює результат: 403 для всіх, нижче). Чужий DELETE дає 404 (ЛР5), повтор власного — 204 за
контрактом ЛР3, і тест переконується, що чужий об'єкт лишився.

| Маршрут | Анонім | Власник (ann) | Сторонній (bob) | Працівник (moderator) |
|---|---|---|---|---|
| `GET /api/v1/decks/{id}` | 401 | 200 | 404 | 200 |
| `GET /api/v2/decks/{id}` | 401 | 200 | 404 | 200 |
| `PATCH /api/v1/decks/{id}` | 401 | 200 | 404 | 404 |
| `PATCH /api/v2/decks/{id}` | 401 | 200 | 404 | 404 |
| `DELETE /api/v1/decks/{id}` | 401 | 204 | 404 (не видаляє) | 404 (не видаляє) |
| `DELETE /api/v2/decks/{id}` | 401 | 204 | 404 (не видаляє) | 404 (не видаляє) |
| `GET /api/v1/decks/{id}/cards` | 401 | 200 | 404 | 200 |
| `POST /api/v1/decks/{id}/cards` | 401 | 201 | 404 | 404 |
| `GET /api/v1/cards/{id}` | 401 | 200 | 404 | 200 |
| `PATCH /api/v1/cards/{id}` | 401 | 200 | 404 | 404 |
| `DELETE /api/v1/cards/{id}` | 401 | 204 | 404 (не видаляє) | 404 (не видаляє) |
| `GET /api/v1/cards/{id}/definition` | 401 | 200 | 404 | 200 |
| `GET /api/v1/attempts/{id}` | 401 | 200 | 404 | 200 |
| `DELETE /api/v1/admin/decks/{id}` | 401 | 403 | 403 | 403 |
| `DELETE /api/v1/admin/cards/{id}` | 401 | 403 | 403 | 403 |

Уся таблиця реалізована параметризацією; поруч лишаються перехресні тести видалення й колекцій
(`tests/e2e/test_cross.py`, ЛР5). `uv run pytest -q tests/e2e/test_access.py` → `60 passed`. Повний
перелік випадків ([access_v.txt](evidence/access_v.txt)), початок:

```text
$ uv run pytest -v -p no:randomly -k access tests/e2e/test_access.py
collected 60 items
test_access[GET-/api/v1/decks/{deck}-None-200-404-200-анонім] PASSED
test_access[GET-/api/v1/decks/{deck}-None-200-404-200-власник] PASSED
test_access[GET-/api/v1/decks/{deck}-None-200-404-200-сторонній] PASSED
test_access[GET-/api/v1/decks/{deck}-None-200-404-200-працівник] PASSED
...
60 passed
```

## 8. Зовнішня межа

Зовнішніх викликів у сервісі не було, тож додано один: визначення слова з картки
(`GET /api/v1/cards/{id}/definition`) через словник dictionaryapi.dev.

- Межа описана протоколом `Dictionary` ([app/clients/dictionary.py](../../app/clients/dictionary.py)) і
  підставляється залежністю `get_dictionary`.
- Таймаут, обрив зв'язку чи нерозбірна відповідь чужого API потрапляють у той самий перелік, що й
  недоступна база, — 503 problem+json з `Retry-After: 5`.

Тести ([tests/e2e/test_dictionary.py](../../tests/e2e/test_dictionary.py)):

- `Found` — успішна підміна: 200 і склад тіла.
- `Slow` — підміна, що кидає `httpx.ReadTimeout`: 503, `Retry-After`, problem+json, без трасування.
- Справжній `FreeDictionary` з перехопленням адреси через respx: таймаут → 503; розбір відповіді й 404
  словника → `definition: null`; `200 []` (формат змінився) → 503. Останній випадок — знахідка рев'ю:
  раніше він давав 500.

respx на неправильній адресі падає з повідомленням ([respx_wrong.txt](evidence/respx_wrong.txt)):

```text
# respx перехоплює лише /walk, а клієнт формує /run — запит не знайдено серед правил
$ uv run python respx_wrong.py
AllMockedAssertionError: RESPX: <Request('GET', 'https://api.dictionaryapi.dev/api/v2/entries/en/run')> not mocked!
```

## 9. Експеримент: зіпсовані рядки

[scripts/mutate_check.py](../../scripts/mutate_check.py) по черзі псує рядок, ганяє весь набір
(`pytest -q --tb=line`) і повертає рядок назад. Свіжий прогін на 229 тестах
([experiment_fresh.txt](evidence/experiment_fresh.txt); після нього `git status` чистий, рядки повернуто):

```text
## 1. межа: правило new_per_day <= daily_goal стало строгим
app/schemas/deck.py: `and new_per_day > daily_goal` -> `and new_per_day >= daily_goal`
$ uv run pytest -q
FAILED tests/e2e/test_bounds.py::test_new_per_day_up_to_goal[дорівнює цілі]
повідомлення:
  tests\e2e\test_bounds.py:46: assert 422 == 201
1 failed, 228 passed in 14.44s

## 2. умова власника: owner_is більше не додає where
app/repositories/common.py: `return [] if owner_id is None else [column == owner_id]` -> `return []`
$ uv run pytest -q
FAILED tests/db/test_repositories.py::test_deck_page_sees_only_owner_and_sorts
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v1/cards/{card}-None-204-204-204-працівник]
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v1/cards/{card}-None-204-204-204-сторонній]
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v1/decks/{deck}-None-204-204-204-працівник]
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v1/decks/{deck}-None-204-204-204-сторонній]
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v2/decks/{deck}-None-204-204-204-працівник]
FAILED tests/e2e/test_access.py::test_access[DELETE-/api/v2/decks/{deck}-None-204-204-204-сторонній]
FAILED tests/e2e/test_collection.py::test_collection_shows_only_own - assert ...
FAILED tests/e2e/test_roles.py::test_moderator_reads_any_deck_but_cannot_change_it
... (ще 27 рядків FAILED; повний перелік — evidence/experiment_fresh.txt)
повідомлення:
  tests\db\test_repositories.py:16: assert 3 == 2
  tests\e2e\test_access.py:76: AssertionError: працівник PATCH /api/v1/cards/{card}: 200
  tests\e2e\test_access.py:76: AssertionError: працівник PATCH /api/v1/decks/{deck}: 200
  tests\e2e\test_access.py:76: AssertionError: працівник PATCH /api/v2/decks/{deck}: 200
  tests\e2e\test_access.py:76: AssertionError: працівник POST /api/v1/decks/{deck}/cards: 201
  tests\e2e\test_access.py:76: AssertionError: сторонній GET /api/v1/attempts/{attempt}: 200
36 failed, 193 passed in 13.94s

## 3. commit: get_session без session.begin() (немає COMMIT)
app/core/db.py: `async with SessionFactory() as session, session.begin():` -> `async with SessionFactory() as session:`
$ uv run pytest -q
FAILED tests/db/test_transaction_boundary.py::test_created_deck_is_committed_before_response
повідомлення:
  tests\db\test_transaction_boundary.py:34: assert 0 == 1
1 failed, 228 passed in 13.64s

## 4. схема відповіді: POST /decks/{id}/cards без -> CardPublic, повертає ORM-об'єкт
app/api/cards.py: `) -> CardPublic: card = await cards.create(` -> `): # type: ignore[no-untyped-def] card = await cards.create(`
app/api/cards.py: `return CardPublic.model_validate(card)` -> `return card`
$ uv run pytest -q
FAILED tests/e2e/test_cards.py::test_card_in_deck_and_canonical_url - Asserti...
FAILED tests/e2e/test_critical.py::test_add_card_takes_slot_and_is_readable
FAILED tests/unit/test_spec_drift.py::test_openapi_not_changed_silently - Ass...
повідомлення:
  tests\e2e\test_cards.py:14: AssertionError: assert {'id': 1, 'de...ack': 'бігти'} == {'deck_id': 1... 'id': 1, ...}
  tests\e2e\test_critical.py:31: AssertionError: assert {'back', 'cre...'front', 'id'} == {'back', 'dec...'front', 'id'}
  tests\unit\test_spec_drift.py:12: AssertionError: Контракт API змінився, а spec.json — ні. Перевір, чи зміна сумісна (tests/test_openapi_compat.py), онови еталон: `uv run python -m scripts.dump_spec`, підн
3 failed, 226 passed in 14.31s

```

| Поломка | Червоні тести | Що це доводить |
|---|---|---|
| 1. межа: `>` → `>=` у правилі `new_per_day ≤ daily_goal` | рівно `test_new_per_day_up_to_goal[дорівнює цілі]` (`assert 422 == 201`) | пара на межі ловить переплутаний знак; значення «за межею» тут не допомогло б |
| 2. умова власника в `where` прибрана | 36: «сторонній» і «працівник» у матриці (DELETE, GET, PATCH, POST), перехресні, колекції, тест репозиторію | зі звіту видно кожен маршрут, де діра |
| 3. COMMIT прибрано з `get_session` | рівно `test_created_deck_is_committed_before_response` (`assert 0 == 1`) | інші 228 тестів підміняють `get_session` і цю поломку не бачать |
| 4. схему відповіді прибрано (ORM-об'єкт назовні) | склад полів у `test_add_card_takes_slot_and_is_readable` і `test_card_in_deck_and_canonical_url`, тест дрейфу | `set(body) == {...}` ловить зайве поле `created_at`; перевірка «200 і не порожньо» — ні |

## 10. Покриття по гілках

```text
$ uv run pytest -q --cov=app --cov-branch --cov-report=term-missing
........................................................................ [ 30%]
........................................................................ [ 60%]
........................................................................ [ 90%]
......................                                                   [100%]
=============================== tests coverage ================================
_______________ coverage: platform win32, python 3.14.0-final-0 _______________
Name                           Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------
app\__init__.py                    0      0      0      0   100%
app\api\__init__.py                0      0      0      0   100%
app\api\admin.py                  10      0      0      0   100%
app\api\attempts.py               20      0      0      0   100%
app\api\auth.py                   32      0      4      0   100%
app\api\cards.py                  40      0      2      0   100%
app\api\deck_docs.py               4      0      0      0   100%
app\api\decks.py                  48      0      4      0   100%
app\api\decks_v2.py               33      0      2      0   100%
app\api\deps.py                   59      0      8      0   100%
app\api\system.py                 46      3      2      0    90%   47-49
app\clients\__init__.py            0      0      0      0   100%
app\clients\dictionary.py         20      0      2      0   100%
app\core\__init__.py               0      0      0      0   100%
app\core\config.py                14      0      0      0   100%
app\core\db.py                    24      6      0      0    75%   49-54
app\core\errors.py                35      0      0      0   100%
app\core\logs.py                   7      2      0      0    71%   11-12
app\core\security.py              36      0      0      0   100%
app\docs.py                        4      0      0      0   100%
app\errors.py                     25      0      0      0   100%
app\main.py                      115     13     24      0    89%   39-45, 50-55
app\models\__init__.py             7      0      0      0   100%
app\models\attempt.py             12      0      0      0   100%
app\models\base.py                 9      0      0      0   100%
app\models\card.py                15      0      0      0   100%
app\models\deck.py                25      0      0      0   100%
app\models\token.py               13      0      0      0   100%
app\models\user.py                21      0      0      0   100%
app\repositories\__init__.py       0      0      0      0   100%
app\repositories\attempt.py       29      0      4      0   100%
app\repositories\card.py          39      0      6      0   100%
app\repositories\common.py        17      1      2      1    89%   34
app\repositories\deck.py          42      0     10      0   100%
app\repositories\token.py         23      0      0      0   100%
app\repositories\user.py          18      0      0      0   100%
app\schemas\__init__.py            0      0      0      0   100%
app\schemas\attempt.py            14      0      0      0   100%
app\schemas\auth.py               16      0      0      0   100%
app\schemas\card.py               27      0      2      0   100%
app\schemas\common.py             23      2      2      0    92%   16-17
app\schemas\deck.py              112      0      6      0   100%
app\services\__init__.py           0      0      0      0   100%
app\services\attempt.py           22      0      4      0   100%
app\services\auth.py              41      0     10      1    98%   60->exit
app\services\card.py              26      0      4      0   100%
app\services\deck.py              23      0      0      0   100%
--------------------------------------------------------------------------
TOTAL                           1146     27     98      2    97%
Required test coverage of 95.0% reached. Total coverage: 97.35%
238 passed in 21.06s

# окремо (coverage json): рядки 1119/1146 = 97.6 %, гілки 92/98 = 93.9 %
```

Два числа: **рядки 97.6 %, гілки 93.9 %** (зведене `Cover` — 97.35 %). Поріг `fail_under = 95`
([pyproject.toml](../../pyproject.toml)) — трохи нижче поточного значення 97.35 %, як захист від регресії. Перший
звіт показав справжню прогалину: фільтри `card_id` і `correct` журналу спроб не перевіряв жоден тест.
Тест дописано (`test_attempt_log_filters`), рядки `attempt.py` 37, 39 тепер покриті.

Свідомо непокриті місця:

1. `app/main.py` 39–45, 50–55 — сторож циклу подій і `lifespan`. `ASGITransport` не запускає lifespan, а
   сторож — нескінченний цикл із `sleep`. Сторож перевірено вимірюванням у ЛР1 (журнал «event loop
   blocked» під `/hash`), lifespan — кожним запуском сервера.
2. `app/core/db.py` 49–54 і `app/api/system.py` 47–49 — `ping()` і `/healthz`. Вони працюють на
   глобальному рушії робочої бази: тест туди не ходить за правилом каркаса. Обидві гілки (200 і 503 при
   зупиненій базі) перевірено наживо в ЛР4 і ЛР6 (`db_up.txt`, `db_down.txt`).
3. `app/schemas/common.py` 16–17 — гілка `UnicodeEncodeError` у `storable`. Самотній сурогат з JSON-тіла
   відкидає вже сам Pydantic (`string_unicode`), до валідатора він не доходить. Гілка лишається як
   страховка для рядків, що прийдуть іншим шляхом. `app/core/logs.py` 11–12 — фільтр журналу: він
   працює лише з конфігом `logging.json` під uvicorn (перевірено наживо в ЛР6).

Прогалини, які в першому звіті лишалися відкритими, закрито тестами
([tests/e2e/test_gaps.py](../../tests/e2e/test_gaps.py)): порожній PATCH → 400 для картки й колоди v2
(`cards.py`, `decks_v2.py`), `null` у полі оновлення картки (`schemas/card.py`), успішне видалення картки
адміном (`admin.py`), вихід із refresh для неактивного користувача (`services/auth.py`). Після цього покриття
рядків 97.6 %, гілок 93.9 %. Лишилися відкритими тільки пункти 1–3 вище і гілка
`app/repositories/common.py` 34 (повторний `raise` для невідомого обмеження бази: у схемі немає обмеження,
якого каталог помилок не знає). Гілку `HTTPException` без зіставленого типу в `app/errors.py` у
цьому прогоні покрито наявним тестом 405/404 (`test_errors.py`), окремого тесту вона не потребує.

## 11. Висновок

Найважливіший дефект, який показали тести цієї роботи, — дефект самих тестів. **Межа транзакції
застосунку ніколи не перевірялась**: з ЛР4 кожен наскрізний тест підміняв `get_session` сесією, що
комітить лише SAVEPOINT. Якби хтось прибрав `session.begin()` (тобто COMMIT), сервіс відповідав би 201 з
бездоганним JSON, а на диску нічого б не з'являлось. 228 тестів лишились би зеленими, і в Swagger UI
теж усе виглядало б правильно: відповідь будується з об'єкта в пам'яті, а повторний GET у тій самій
сесії бачить незакомічений рядок. Знайшов це лише експеримент із зіпсованим рядком, після чого з'явився
тест зі справжньою `get_session` та іншим з'єднанням (`assert 0 == 1` на поломці).

Друга знахідка — прогалина, яку показав звіт `--cov-branch`: фільтри журналу спроб не перевірялись
жодним тестом. Через Swagger UI вони «працювали», бо ручний запит без фільтра повертав правдоподібний
список. Третя — у зовнішній межі: відповідь словника в неочікуваному форматі давала 500. Ручна перевірка
цього не показала б ніколи, бо справжній словник відповідає правильно.

## Скріншоти

Усі скріншоти — рендер тексту реальних запусків, що лежать у `evidence/` (тест у терміналі,
сервер піднімати не потрібно).

1. Увесь набір 238 passed, і поділ за рівнями: unit 19, e2e 214, db 5.

![Увесь набір 238 passed, і поділ за рівнями: unit 19, e2e 214, db 5.](screenshots/pytest_levels.png)

2. Доказ незалежності: `-k`, випадковий і зворотний порядок, `count(*) = 0` і `psql -l` з обома тестовими базами.

![Доказ незалежності: `-k`, випадковий і зворотний порядок, `count(*) = 0` і `psql -l` з обома тестовими базами.](screenshots/isolation_runs.png)

3. `async def test: assert False` справді падає завдяки `asyncio_mode = "auto"`.

![`async def test: assert False` справді падає завдяки `asyncio_mode = "auto"`.](screenshots/async_mode.png)

4. Конфігурація `pyproject.toml`: `asyncio_mode`, `testpaths`, маркер, `branch`, `fail_under`.

![Конфігурація `pyproject.toml`: `asyncio_mode`, `testpaths`, маркер, `branch`, `fail_under`.](screenshots/config.png)

5. Список критичного шляху `tests/CRITICAL.md`: маршрути й обґрунтування.

![Список критичного шляху `tests/CRITICAL.md`: маршрути й обґрунтування.](screenshots/CRITICAL.png)

6. Наскрізні тести критичного шляху, межа транзакції й гонки (`-v`).

![Наскрізні тести критичного шляху, межа транзакції й гонки (`-v`).](screenshots/critical_v.png)

7. Межі парами з кожного краю: 26 окремих рядків з іменами `[нижче]`, `[мінімум]`, `[максимум]`, `[вище]`.

![Межі парами з кожного краю: 26 окремих рядків з іменами `[нижче]`, `[мінімум]`, `[максимум]`, `[вище]`.](screenshots/bounds_v.png)

8. Матриця прав: 60 випадків (15 маршрутів × 4 ролі) з параметризації.

![Матриця прав: 60 випадків (15 маршрутів × 4 ролі) з параметризації.](screenshots/access_v.png)

9. Зовнішня межа й формат помилок: успіх, таймаут → 503 з `Retry-After`, respx, problem+json.

![Зовнішня межа й формат помилок: успіх, таймаут → 503 з `Retry-After`, respx, problem+json.](screenshots/dictionary_v.png)

10. respx на неправильній адресі падає: `not mocked`.

![respx на неправильній адресі падає: `not mocked`.](screenshots/respx_wrong.png)

11. Тест міграцій падає на `alembic check` після поля моделі без міграції, а після прибирання поля проходить.

![Тест міграцій падає на `alembic check` після поля моделі без міграції, а після прибирання поля проходить.](screenshots/migrations.png)

12. Тест міграцій на `flashcards_migr_test` проходить на чистій базі.

![Тест міграцій на `flashcards_migr_test` проходить на чистій базі.](screenshots/migrations_v.png)

13. Експеримент із чотирма зіпсованими рядками: який тест почервонів і з яким повідомленням.

![Експеримент із чотирма зіпсованими рядками: який тест почервонів і з яким повідомленням.](screenshots/experiment_fresh.png)

14. Звіт `--cov=app --cov-branch --cov-report=term-missing`: покриття, колонка Missing.

![Звіт `--cov=app --cov-branch --cov-report=term-missing`: покриття, колонка Missing.](screenshots/coverage_fresh.png)

15. `ruff check` і `mypy` без зауважень.

![`ruff check` і `mypy` без зауважень.](screenshots/lint.png)

