# Звіт до ЛР8. Тести, що ловлять регресії

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 8. Каркас тестів, критичний шлях, межі, права, зовнішня межа, покриття
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Гілка: `lab-08` (у методичці — `lab-08-tests`). Запит на злиття: _після публікації репозиторію_.
- Запуск тестів: `make test` (піднімає базу, накочує міграції, `pytest --cov`); окремо — `uv run pytest -q`.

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
працівника. Чужий DELETE дає 204 за контрактом, і тест переконується, що об'єкт лишився:
`uv run pytest -q tests/e2e/test_access.py` → `60 passed`; увесь набір → `228 passed`.

Тести шляху помилки після рев'ю твердять увесь формат: 409-дубль — код, `content-type`, `type`, `title`,
`detail` і власне поле; 422 — `type`, `title`, `detail`; новий тест на зіпсоване JSON-тіло. Він знайшов
розбіжність: контракт і OpenAPI обіцяли 400 на тіло, що не розбирається, а FastAPI віддає 422 (як і пише
методичка: «зламане тіло 422»). Виправлено документ, а не код: 400 лишився тільки на порожньому PATCH.
Увесь набір — `229 passed`.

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
нинішній набір зі 196 тестів — 12.8 с.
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
`id == 1` та рівно один рядок у `decks` ([isolation.txt](evidence/isolation.txt)):

```text
$ uv run pytest -q tests/test_isolation.py
2 passed in 0.58s
$ uv run pytest -q tests/test_isolation.py -k first
1 passed, 1 deselected in 0.56s
$ uv run pytest -q tests/test_isolation.py -k second
1 passed, 1 deselected in 0.54s
$ uv run pytest -v tests/test_isolation.py --randomly-seed=1   # випадковий порядок
tests/test_isolation.py::test_second_deck_is_alone_too PASSED
tests/test_isolation.py::test_first_deck_is_alone PASSED
============================== 2 passed in 0.63s ==============================
$ uv run pytest -v tests/test_isolation.py --randomly-seed=2   # випадковий порядок
tests/test_isolation.py::test_second_deck_is_alone_too PASSED
tests/test_isolation.py::test_first_deck_is_alone PASSED
============================== 2 passed in 0.74s ==============================
$ uv run pytest -v tests/test_isolation.py --randomly-seed=3   # випадковий порядок
tests/test_isolation.py::test_first_deck_is_alone PASSED
tests/test_isolation.py::test_second_deck_is_alone_too PASSED
============================== 2 passed in 0.63s ==============================
$ uv run pytest -v -p no:randomly tests/test_isolation.py::test_second_deck_is_alone_too tests/test_isolation.py::test_first_deck_is_alone   # зворотний порядок
tests/test_isolation.py::test_second_deck_is_alone_too PASSED
tests/test_isolation.py::test_first_deck_is_alone PASSED
============================== 2 passed in 0.61s ==============================
$ docker compose exec db psql -U app -d flashcards_test -c "select count(*) from decks"   # після прогонів: до диска нічого не дійшло
 count 
-------
     0
(1 row)
```

Увесь набір за замовчуванням іде у випадковому порядку (pytest-randomly). Три прогони поспіль перед
перебудовою каркаса дали `127 passed` кожен. Поділ за рівнями ([pytest.txt](evidence/pytest.txt)):

```text
$ uv run pytest -q
196 passed in 12.77s

$ uv run pytest -q tests/unit
19 passed in 0.35s
$ uv run pytest -q tests/e2e
172 passed in 11.65s
$ uv run pytest -q tests/db
5 passed in 1.49s
```

Модульний рівень (`tests/unit`: формат помилки, шари, приклади, еталон специфікації) не чіпає базу й
займає 0.35 с.

## 5. Наскрізні тести критичного шляху

[tests/e2e/test_critical.py](../../tests/e2e/test_critical.py). Кожен тест містить чотири групи тверджень:
код стану, склад полів (`set(body) == CARD`), обіцяний заголовок (`Location`, `Deprecation`) і побічний
результат у базі окремим SQL-запитом через ту саму сесію (лічильник `card_slots`, кількість карток і
спроб, `archived_at`). Видалення перевіряється двічі (204 і 204), а створення — повторним GET за
`Location`.

[tests/db/test_transaction_boundary.py](../../tests/db/test_transaction_boundary.py) перевіряє **справжню**
`get_session`: решта наскрізних тестів її підміняє. Фабрика сесій дивиться в тестову базу, запит іде без
підміни, а рядок шукається іншим з'єднанням. Без цього тесту прибраний COMMIT не помітив би жоден із 195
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

[tests/e2e/test_access.py](../../tests/e2e/test_access.py): два `parametrize` (7 маршрутів × 4 ролі) дають
28 випадків з одного тіла тесту. Дані — колода, картка й спроба ann.

| Маршрут | Анонім | Власник (ann) | Сторонній (bob) | Працівник (moderator) |
|---|---|---|---|---|
| `GET /api/v1/decks/{id}` | 401 | 200 | 404 | 200 |
| `GET /api/v2/decks/{id}` | 401 | 200 | 404 | 200 |
| `GET /api/v1/decks/{id}/cards` | 401 | 200 | 404 | 200 |
| `PATCH /api/v2/decks/{id}` | 401 | 200 | 404 | 404 |
| `GET /api/v1/cards/{id}` | 401 | 200 | 404 | 200 |
| `PATCH /api/v1/cards/{id}` | 401 | 200 | 404 | 404 |
| `GET /api/v1/attempts/{id}` | 401 | 200 | 404 | 200 |

Уся таблиця реалізована параметризацією; поруч лишаються перехресні тести видалення й колекцій
(`tests/e2e/test_cross.py`, ЛР5). Фрагмент звіту ([access.txt](evidence/access.txt)):

```text
$ uv run pytest -v -p no:randomly tests/e2e/test_access.py
tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}-None-200-анонім] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}-None-200-власник] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}-None-200-сторонній] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}-None-200-працівник] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v2/decks/{deck}-None-200-анонім] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v2/decks/{deck}-None-200-власник] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v2/decks/{deck}-None-200-сторонній] PASSED
tests/e2e/test_access.py::test_access[GET-/api/v2/decks/{deck}-None-200-працівник] PASSED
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
(`pytest -q --tb=line`) і повертає рядок назад ([experiment.txt](evidence/experiment.txt)):

```text
## 1. межа: правило new_per_day <= daily_goal стало строгим
app/schemas/deck.py: `and new_per_day > daily_goal` -> `and new_per_day >= daily_goal`
$ uv run pytest -q
FAILED tests/e2e/test_bounds.py::test_new_per_day_up_to_goal[дорівнює цілі]
повідомлення:
  tests\e2e\test_bounds.py:46: assert 422 == 201
1 failed, 194 passed in 13.09s

## 2. умова власника: owner_is більше не додає where
app/repositories/common.py: `return [] if owner_id is None else [column == owner_id]` -> `return []`
$ uv run pytest -q
FAILED tests/db/test_repositories.py::test_deck_page_sees_only_owner_and_sorts
FAILED tests/e2e/test_access.py::test_access[GET-/api/v1/attempts/{attempt}-None-200-сторонній]
FAILED tests/e2e/test_access.py::test_access[GET-/api/v1/cards/{card}-None-200-сторонній]
FAILED tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}-None-200-сторонній]
FAILED tests/e2e/test_access.py::test_access[GET-/api/v1/decks/{deck}/cards-None-200-сторонній]
FAILED tests/e2e/test_access.py::test_access[GET-/api/v2/decks/{deck}-None-200-сторонній]
FAILED tests/e2e/test_access.py::test_access[PATCH-/api/v1/cards/{card}-body5-404-працівник]
FAILED tests/e2e/test_access.py::test_access[PATCH-/api/v1/cards/{card}-body5-404-сторонній]
FAILED tests/e2e/test_access.py::test_access[PATCH-/api/v2/decks/{deck}-body3-404-працівник]
FAILED tests/e2e/test_access.py::test_access[PATCH-/api/v2/decks/{deck}-body3-404-сторонній]
FAILED tests/e2e/test_collection.py::test_collection_shows_only_own - assert ...
FAILED tests/e2e/test_cross.py::test_bob_cannot_change_ann_object[PATCH-/cards/{card}-body1]
FAILED tests/e2e/test_cross.py::test_bob_cannot_change_ann_object[PATCH-/decks/{deck}-body0]
FAILED tests/e2e/test_cross.py::test_bob_cannot_change_ann_object[POST-/attempts-body3]
FAILED tests/e2e/test_cross.py::test_bob_cannot_change_ann_object[POST-/decks/{deck}/cards-body2]
FAILED tests/e2e/test_cross.py::test_bob_cannot_delete_ann_object[/cards/{card}]
FAILED tests/e2e/test_cross.py::test_bob_cannot_delete_ann_object[/decks/{deck}]
FAILED tests/e2e/test_cross.py::test_bob_cannot_read_ann_object[/attempts/{attempt}]
FAILED tests/e2e/test_cross.py::test_bob_cannot_read_ann_object[/cards/{card}]
FAILED tests/e2e/test_cross.py::test_bob_cannot_read_ann_object[/decks/{deck}/cards]
FAILED tests/e2e/test_cross.py::test_bob_cannot_read_ann_object[/decks/{deck}]
FAILED tests/e2e/test_cross.py::test_collections_are_disjoint_and_complete[attempts]
FAILED tests/e2e/test_cross.py::test_collections_are_disjoint_and_complete[cards]
FAILED tests/e2e/test_cross.py::test_collections_are_disjoint_and_complete[decks]
FAILED tests/e2e/test_roles.py::test_moderator_reads_any_deck_but_cannot_change_it
повідомлення:
  tests\db\test_repositories.py:16: assert 3 == 2
  tests\e2e\test_access.py:51: AssertionError: працівник PATCH /api/v1/cards/{card}: 200
  tests\e2e\test_access.py:51: AssertionError: працівник PATCH /api/v2/decks/{deck}: 200
  tests\e2e\test_access.py:51: AssertionError: сторонній GET /api/v1/attempts/{attempt}: 200
  tests\e2e\test_access.py:51: AssertionError: сторонній GET /api/v1/cards/{card}: 200
  tests\e2e\test_access.py:51: AssertionError: сторонній GET /api/v1/decks/{deck}/cards: 200
25 failed, 170 passed in 12.65s

## 3. commit: get_session без session.begin() (немає COMMIT)
app/core/db.py: `async with SessionFactory() as session, session.begin():` -> `async with SessionFactory() as session:`
$ uv run pytest -q
FAILED tests/db/test_transaction_boundary.py::test_created_deck_is_committed_before_response
повідомлення:
  tests\db\test_transaction_boundary.py:34: assert 0 == 1
1 failed, 194 passed in 12.70s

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
3 failed, 192 passed in 12.53s
```

| Поломка | Червоні тести | Що це доводить |
|---|---|---|
| 1. межа: `>` → `>=` у правилі `new_per_day ≤ daily_goal` | рівно `test_new_per_day_up_to_goal[дорівнює цілі]` | пара на межі ловить переплутаний знак; значення «за межею» тут не допомогло б |
| 2. умова власника в `where` прибрана | 25: усі «сторонній» і PATCH «працівник» у матриці, перехресні, колекції, тест репозиторію | зі звіту видно кожен маршрут, де діра |
| 3. COMMIT прибрано з `get_session` | рівно `test_created_deck_is_committed_before_response` (`assert 0 == 1`) | інші 195 тестів підміняють `get_session` і цю поломку не бачать |
| 4. схему відповіді прибрано (ORM-об'єкт назовні) | склад полів у `test_add_card_takes_slot_and_is_readable` і `test_card_in_deck_and_canonical_url`, тест дрейфу | `set(body) == {...}` ловить зайве поле `created_at`; перевірка «200 і не порожньо» — ні |

## 10. Покриття по гілках

```text
$ uv run pytest -q --cov=app --cov-branch --cov-report=term-missing
_______________ coverage: platform win32, python 3.14.0-final-0 _______________

Name                           Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------
app\__init__.py                    0      0      0      0   100%
app\api\__init__.py                0      0      0      0   100%
app\api\admin.py                  10      1      0      0    90%   22
app\api\attempts.py               20      0      0      0   100%
app\api\auth.py                   32      0      4      0   100%
app\api\cards.py                  39      1      2      1    95%   90
app\api\deck_docs.py               4      0      0      0   100%
app\api\decks.py                  46      0      4      0   100%
app\api\decks_v2.py               32      2      2      1    91%   74, 81
app\api\deps.py                   56      0      6      0   100%
app\api\system.py                 48      3      4      0    90%   52-54
app\clients\__init__.py            0      0      0      0   100%
app\clients\dictionary.py         20      0      2      0   100%
app\core\__init__.py               0      0      0      0   100%
app\core\config.py                15      0      0      0   100%
app\core\db.py                    24      6      0      0    75%   49-54
app\core\errors.py                35      0      0      0   100%
app\core\logs.py                   7      2      0      0    71%   11-12
app\core\security.py              36      0      0      0   100%
app\docs.py                        4      0      0      0   100%
app\errors.py                     25      0      0      0   100%
app\main.py                      115     16     24      1    86%   39-45, 50-55, 185-187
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
app\schemas\card.py               25      1      2      1    93%   42
app\schemas\common.py             23      2      2      0    92%   16-17
app\schemas\deck.py              113      0      6      0   100%
app\services\__init__.py           0      0      0      0   100%
app\services\attempt.py           22      0      4      0   100%
app\services\auth.py              41      1     10      2    94%   55, 60->exit
app\services\card.py              26      0      4      0   100%
app\services\deck.py              23      0      0      0   100%
--------------------------------------------------------------------------
TOTAL                           1141     36     98      7    96%
Required test coverage of 95.0% reached. Total coverage: 96.21%
196 passed in 14.27s

# окремо (coverage json): рядки 1105/1141 = 96.8%, гілки 87/98 = 88.8%
```

Два числа: **рядки 96.8 %, гілки 88.8 %** (зведене `Cover` — 96.2 %). Поріг `fail_under = 95`
([pyproject.toml](../../pyproject.toml)) — трохи нижче поточного значення, як захист від регресії. Перший
звіт показав справжню прогалину: фільтри `card_id` і `correct` журналу спроб не перевіряв жоден тест.
Тест дописано (`test_attempt_log_filters`), рядки `attempt.py` 37, 39 тепер покриті.

Свідомо непокриті місця:

1. `app/main.py` 39–45, 50–55 — сторож циклу подій і `lifespan`. `ASGITransport` не запускає lifespan, а
   сторож — нескінченний цикл із `sleep`. Сторож перевірено вимірюванням у ЛР1 (журнал «event loop
   blocked» під `/hash`), lifespan — кожним запуском сервера.
2. `app/core/db.py` 49–54 і `app/api/system.py` 52–54 — `ping()` і `/healthz`. Вони працюють на
   глобальному рушії робочої бази: тест туди не ходить за правилом каркаса. Обидві гілки (200 і 503 при
   зупиненій базі) перевірено наживо в ЛР4 і ЛР6 (`db_up.txt`, `db_down.txt`).
3. `app/schemas/common.py` 16–17 — гілка `UnicodeEncodeError` у `storable`. Самотній сурогат з JSON-тіла
   відкидає вже сам Pydantic (`string_unicode`), до валідатора він не доходить. Гілка лишається як
   страховка для рядків, що прийдуть іншим шляхом. `app/core/logs.py` 11–12 — фільтр журналу: він
   працює лише з конфігом `logging.json` під uvicorn (перевірено наживо в ЛР6).

## 11. Висновок

Найважливіший дефект, який показали тести цієї роботи, — дефект самих тестів. **Межа транзакції
застосунку ніколи не перевірялась**: з ЛР4 кожен наскрізний тест підміняв `get_session` сесією, що
комітить лише SAVEPOINT. Якби хтось прибрав `session.begin()` (тобто COMMIT), сервіс відповідав би 201 з
бездоганним JSON, а на диску нічого б не з'являлось. 195 тестів лишились би зеленими, і в Swagger UI
теж усе виглядало б правильно: відповідь будується з об'єкта в пам'яті, а повторний GET у тій самій
сесії бачить незакомічений рядок. Знайшов це лише експеримент із зіпсованим рядком, після чого з'явився
тест зі справжньою `get_session` та іншим з'єднанням (`assert 0 == 1` на поломці).

Друга знахідка — прогалина, яку показав звіт `--cov-branch`: фільтри журналу спроб не перевірялись
жодним тестом. Через Swagger UI вони «працювали», бо ручний запит без фільтра повертав правдоподібний
список. Третя — у зовнішній межі: відповідь словника в неочікуваному форматі давала 500. Ручна перевірка
цього не показала б ніколи, бо справжній словник відповідає правильно.
