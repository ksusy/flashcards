# Звіт до ЛР7. OpenAPI як контракт

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 7. Документація, за якою чужий розробник під'єднується без запитань
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Гілка: `lab-07` (у методичці — `lab-07-openapi`). Запит на злиття: _після публікації репозиторію_.
- Приймальний сценарій: вхід → колода → картка → відповідь на картку з `Idempotency-Key` → журнал спроб.

## 0. Мета, умови й технології

**Мета.** Довести документацію сервісу до стану, за яким чужий розробник під'єднується без запитань: метадані,
структура, повні оголошення маршрутів, робочі приклади, два автоматичні перевірники узгодженості й клієнт,
згенерований зі `spec.json`.

**Що було на вході й на виході.** На вході — сервіс із ЛР1–ЛР6 (токени, формат помилок RFC 9457, дві версії
колод) і документ, який FastAPI зібрав сам: `info.version` `0.1.0`, без `servers`, operationId на кшталт
`remove_card_api_v1_admin_cards__card_id__delete`, 32 операції без `description`. На виході — 26 операцій
(службові прибрано) з описами, прикладами й кодами; зафіксований `spec.json`; тести дрейфу й валідності
прикладів; прогін schemathesis без 5xx; клієнт, яким виконано приймальний сценарій у чистому проєкті.

**Технології.** Python 3.12, FastAPI (`app.openapi()`, `openapi_tags`, `servers`, `generate_unique_id_function`,
`responses`, `openapi_examples`), Pydantic v2 (`Field`, `json_schema_extra`, `model_validate`), pytest, schemathesis
(генератор запитів за схемою), openapi-python-client (`uvx`), uv, PostgreSQL у docker, curl, Swagger UI, ruff, mypy.

**Умови методички і де вони виконані** (докази — у розділах нижче й у `evidence/`):

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1. `scripts/dump_spec.py` (`indent=2`, `sort_keys`, `ensure_ascii=False`); два запуски — нуль рядків у `git diff`; `grep -c operationId` | так: 26 операцій, diff порожній | розд. 1, `steps_check.txt` |
| Крок 1. `docs/review.md`, щонайменше 10 питань читача | так: 15 | розд. 2 |
| Крок 2. `title`, `version` (версія API, не стандарту), `description`, `servers`, `openapi_tags` з описами в порядку читання | так, із застереженням: `servers` — `/` і `localhost:8000`; публічної (зовнішньої) адреси ще немає, вона з'явиться з розгортанням у ЛР10 | розд. 3, `steps_check.txt`, скріншот `docs_overview` |
| Крок 2. Розділ `default` порожній, у `spec.json` `info.version` | так: тега `default` немає | `steps_check.txt` |
| Крок 3. Правило operationId на рівні застосунку, записане в `docs/review.md`; без `__` і фрагментів шляху | так: `{тег}_{функція}`; правило задано на застосунку, а не на кожному роутері (результат той самий) | розд. 3, `steps_check.txt` |
| Крок 3. Службові маршрути `include_in_schema=False`; `/healthz` дає 200, у `spec.json` його немає | так; вимірювальні додатково закриті роллю admin | розд. 3, `steps_check.txt` |
| Крок 4. `summary`, `description` і анотація повернення на кожному маршруті; `status_code` там, де не 200 | так: аудит порожній | розд. 4, `spec_audit.txt` |
| Крок 4. `limit` має `maximum: 100`; `?limit=1000` дає 422 з посиланням на межу | так | `steps_check.txt`, `error_codes.txt`, скріншот `swagger_decks_list_limit` |
| Крок 5. Місця відмови зіставлено з `responses` зі схемою `Problem`; перелік «лише 200/201/422» порожній | так (13 `raise`; аудит ДО/ПІСЛЯ) | розд. 4, `spec_audit.txt` |
| Крок 5. Кожен код із `responses` відтворено запитом, тіло має `type`, `title`, `status`, `detail` | так; опис 400 уточнено до битого UTF-8, хибний JSON — 422 (див. застереження) | `error_codes.txt`, `body_400.txt` |
| Крок 6. Приклад на кожну схему входу (`json_schema_extra`), названі приклади, `Field(description=...)` | так: 9 схем, названі приклади на двох маршрутах | розд. 5, скріншоти `swagger_decks_v2_create`, `swagger_attempts_create`, `swagger_schema_DeckCreateV2` |
| Крок 6. Тест валідності прикладів; `assert examples` падає на моделі без прикладу | так; навмисна поломка | розд. 5, `examples_break.txt` |
| Крок 6. Приклади з документа в curl для трьох складних маршрутів дають 2xx | так: три приклади, 201 | розд. 5, `examples_curl.txt`, скріншот `swagger_register_example_201` |
| Крок 7. Закомічений `spec.json` і тест дрейфу з текстом-інструкцією; тест не перезаписує еталон | так | розд. 6, `drift.txt` |
| Крок 7. `pytest -q` не менше 18 passed | так: 131 passed | розд. 6, `checks_now.txt` |
| Крок 7. Прогін генератора запитів: токен, заповнена база, без жодного 500, частка 401 менша за 10 % | так: 0 за 5xx, 401 — 3.1 % | розд. 7, `schemathesis_2.txt` |
| Крок 8. Клієнт зі `spec.json` у `gen/` (у `.gitignore`), без попереджень; модулі за тегами, функції за правилом | так | розд. 8, `client.txt`, `acceptance_run.txt` |
| Крок 8. Жодна функція не має типу результату `Any` | так, крім шести DELETE з 204 без тіла | розд. 8 |
| Крок 8. Тонкий шар: повтор на 503, власний виняток на 409; приймальний сценарій у чистому проєкті | так | розд. 8, `acceptance_run.txt` |
| Індивідуальне завдання: приймальний сценарій власного варіанта | так: вхід → колода → картка → відповідь з `Idempotency-Key` → журнал спроб | розд. 8 |
| Індивідуальне завдання: названі приклади щонайменше на двох маршрутах | так: `POST /api/v2/decks`, `POST /api/v1/attempts` | розд. 5 |
| Гілка `lab-07-openapi` | застереження: гілка названа `lab-07` за правилом проєкту | шапка |

**Чесні застереження.**

- Опис 400 у `spec.json` на маршрутах із тілом раніше звучав «тіло не розбирається», а це правда лише для
  битого UTF-8 (400, `type: about:blank`, `detail: There was an error parsing the body`). Синтаксично хибний
  JSON дає 422 `json_invalid` ([body_400.txt](evidence/body_400.txt)). Виправлено: опис 400 тепер «тіло не
  декодується як UTF-8», у контракті окремо записано, що хибний JSON — 422, порожній PATCH — 400, а тест
  `test_unparseable_body_codes_match_spec` перевіряє обидва коди. Лишати 400 на всіх маршрутах із тілом,
  а не лише на PATCH, довелося тому, що битий UTF-8 справді дає 400 на кожному з них; прибрати його з
  документа означало б залишити відповідь, якої немає в специфікації (schemathesis позначає її як ST103).
  Тип `about:blank` для цієї відповіді — свідомо: її формує фреймворк до схеми, власний вид помилки каталог
  ЛР6 для неї не має, а RFC 9457 допускає `about:blank` для відповідей без власної семантики.
- Після злиття виправлення ЛР5 (`DELETE` чужого об'єкта — 404) описи `DELETE` у `spec.json`, `info.description`
  і `docs/review.md` оновлено: чужий — 404, повтор власного — 204.
- Публічна адреса в `servers` відсутня (ЛР10).
- Два правила між полями (`new_per_day > daily_goal`, `\u0000` у пошті) схемою не виразити: лишено свідомо,
  описано в `description` (розд. 7).

**Питання вхідного контролю** (короткі відповіді; повніше — `reports/lab07-explain.md`):

1. FastAPI документує оголошення, а не поведінку: тіло функції він не читає, а `raise` може стояти кількома
   рівнями нижче. Код 404 треба додати вручну в `responses`.
2. `openapi` — версія стандарту, `info.version` — версія вашого API. Якщо поставити `3.1.0`, клієнт опублікується
   з версією стандарту, і «працює на 1.3.0, падає на 1.4.0» не сформулювати.
3. З тега — модуль клієнта (`api/decks_v2/`), з `operationId` — назва функції (`decks_v2_create`).
4. `sort_keys=True` фіксує порядок ключів: без нього перестановка `include_router` дає diff на тисячі рядків
   без зміни змісту, і перевірки на дрейф стають марними.
5. Аргумент `responses={409: {"model": Problem, ...}}`. Поведінку маршруту він не змінює, лише описує документ.
6. Приклад `{"days": 60}` при `le=30` обіцяє робочий запит, а дає 422: ніхто його не перевіряє (ні Pydantic, ні
   Swagger), тож він гірший за відсутній.
7. Тест, що сам оновлює еталон, не впаде ніколи, а контракт зміниться непомітно для рецензента. Оновлення
   еталона — окрема команда людини.

## 1. Коміти

| Коміт | Що |
|---|---|
| `c1062bf` | `scripts/dump_spec.py`, еталон `spec.json` (перенесено з `docs/openapi.json`), питання читача `docs/review.md` |
| `d844f17` | чекліст |
| `e17c930` | `info.version` 1.7.0, `servers`, теги з описами, operationId `{тег}_{функція}`, службові маршрути поза документом |
| `5df52c3` | `summary` і `description` на всіх маршрутах, описи параметрів і полів, `scripts/spec_audit.py` |
| `4925539` | приклад на кожну схему тіла, названі приклади, тест валідності прикладів |
| `5cf6030` | тест дрейфу з інструкцією людині, `docs/CHANGELOG.md` |
| `cf02f37` | дефекти з прогону schemathesis виправлено, тести |
| `fc88ecc` | клієнт зі `spec.json`, тонкий шар, приймальний сценарій у чистому проєкті |

Знімок стабільний: два запуски `uv run python -m scripts.dump_spec` підряд дають нуль рядків у `git diff`
(`sort_keys=True`, `ensure_ascii=False`, без дат і хешів у документі).

## 2. Питання читача і де вони закриті

[docs/review.md](../../docs/review.md) — 15 питань стороннього розробника, знятих зі `spec.json` на початку
роботи (32 операції, `info.version` `0.1.0`, без `servers`, operationId на кшталт
`remove_card_api_v1_admin_cards__card_id__delete`):

| # | Питання читача | Де закрито в документі |
|---|---|---|
| 1 | Яка версія API? `0.1.0` — це чернетка чи реліз? | `info.version` = `1.7.0` (app/docs.py), журнал змін — docs/CHANGELOG.md |
| 2 | На який хост слати запити? «Try it out» іде в `/` поточної сторінки. | `servers`: `/` (той самий хост) і `http://localhost:8000` (`make run`). Публічна адреса — **доробка ЛР10** |
| 3 | З чого почати: як отримати токен і що з ним робити? | `info.description` («Почніть тут») і опис тегу `auth`; кнопка Authorize (`OAuth2PasswordBearer`) |
| 4 | Чому колоди в розділі «decks v1 (застаріла)» і «decks v2» — яку брати новому клієнту? | описи тегів `decks_v2` («для нових клієнтів») і `decks` («застаріла, вимкнення 30.06.2027»), `deprecated: true` |
| 5 | Що таке `card_slots`, `cards_count`, `settings`, `archived_at` — звідки беруться значення? | `description` полів у схемах (`card_slots`, `cards_count`, `archived_at`) і опис тегу `cards`; `settings` — приклад у схемі |
| 6 | Чому методи клієнта зватимуться `remove_card_api_v1_admin_cards__card_id__delete`? | правило operationId `{тег}_{функція}`: `admin_remove_card`, `decks_v2_create` |
| 7 | Що означають `/sync`, `/async`, `/hash`, `/hash-thread` і чи їх можна кликати в бою? | прибрано з документа (`include_in_schema=False`) і закрито залежністю `require_role(Role.admin)` з ЛР5: аноніму 401, іншим ролям 403 |
| 8 | Які значення має `sort` і за чим сортується за замовчуванням? | `description` параметра `sort` і операцій списку: за замовчуванням `created_at`, хвіст — `id` |
| 9 | Що робить `Idempotency-Key` і що буде на повтор з іншим тілом? | `description` операції `attempts_create`, названі приклади, опис тегу `attempts` |
| 10 | Що дає `DELETE` чужої колоди й повтор власного `DELETE`? | `info.description` («Чуже не видно») і `description` операцій `*_remove` |
| 11 | Що буде з картками, якщо колоду заархівувати? Чи можна їх видаляти? | `description` операцій `cards_create_in_deck`, `cards_update`, `cards_remove` (409 `deck-archived`; видаляти можна) |
| 12 | Який приклад тіла можна просто скопіювати в curl? Згенеровані `"string"` і `0` не проходять перевірку. | приклади на кожній схемі тіла (`json_schema_extra`) і названі приклади; tests/test_examples.py |
| 13 | Як оновлювати токен і що означає 401 після повторного refresh? | `description` операції `auth_refresh` і `info.description` |
| 14 | Які коди помилок бувають і як їх розрізняти в коді клієнта? | схема `Problem` у кожній відповіді 4xx; каталог — docs/errors.md (посилання в `info.description`); опис 409 перелічує види |
| 15 | Що повертає `/auth/token` у разі невірного пароля і чи можна відрізнити «немає пошти»? | `description` операції `auth_login`: однакова відповідь 401 |

Незакрите — лише публічна адреса в `servers`: вона з'явиться з розгортанням у ЛР10.

## 3. Правило operationId

`operationId = {перший тег}_{назва функції}`. Правило задано один раз у
`FastAPI(generate_unique_id_function=operation_id)` ([app/main.py](../../app/main.py)), функції маршрутів
названі дією. Три назви методів у згенерованому клієнті:

- `flashcards_client.api.decks_v2.decks_v2_create`
- `flashcards_client.api.cards.cards_list_all`
- `flashcards_client.api.auth.auth_login`

Чому схема не зміниться: з першою генерацією клієнта назви методів стали частиною контракту. Тег (модуль
клієнта) і назва функції (метод) — короткі англійські слова без шляху й методу HTTP, тож рефакторинг
шляхів їх не зачепить. Перейменування тепер — несумісна зміна, яку ловить `tests/test_spec_drift.py`.
Метадані (версія, сервери, теги в порядку читання: `auth` → `decks_v2` → `cards` → `attempts` → `decks` →
`admin`) — у [app/docs.py](../../app/docs.py). Розділу `default` у документі немає.

Службові маршрути (`/health`, `/healthz`, вимірювальні `/sync`, `/async`, `/hash`, `/hash-thread`) прибрано
з документа. Приховання — не захист: вимірювальні маршрути (0.2 с CPU на запит) закрито залежністю
`require_role(Role.admin)` з ЛР5 — аноніму 401, іншим ролям 403 (тест `test_lab1_routes_only_for_admin`).

## 4. Місця відмови і коди в документі

```text
$ grep -rnE "raise [A-Z][a-zA-Z]+\(" app/ | grep -v ValueError   # місця відмови в коді
app/api/auth.py: raise Unauthorized("невірна пошта або пароль")
app/api/cards.py: raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
app/api/decks.py: raise Gone(
app/api/decks.py: raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
app/api/decks_v2.py: raise EmptyUpdate("PATCH без жодного поля нічого не змінює")
app/api/deps.py: raise Unauthorized("недійсний або прострочений access-токен")
app/api/deps.py: raise Forbidden(f"дія потребує ролі {'/'.join(roles)}", required_role=roles[0]
app/api/deps.py: raise NotFound(f"{what} не знайдено")
app/api/system.py: raise Unavailable("немає з'єднання з базою даних")
app/services/attempt.py: raise KeyReused("цей Idempotency-Key уже застосовано до іншої
app/services/card.py: raise DeckArchived(
app/services/card.py: raise NoCardSlots(
app/services/deck.py: raise GoalExceeded(str(exc), new_per_day=new, daily_goal=goal) from exc
усього: 13  (+ flush() у app/repositories/common.py перекладає 4 обмеження бази)

$ uv run python -m scripts.spec_audit <spec.json на початку ЛР7, коміт c1062bf>   # ДО
операцій: 32
лише 200/201/422: ['GET /async', 'GET /hash', 'GET /hash-thread', 'GET /health', 'GET /sync']
без description: ['remove_card_api_v1_admin_cards__card_id__delete', 'remove_deck_api_v1_admin_decks__deck_id__delete', 'list_attempts_api_v1_attempts_get', 'create_attempt_api_v1_attempts_post', 'get_attempt_api_v1_attempts__attempt_id__get', 'logout_api_v1_auth_logout_post', 'me_api_v1_auth_me_get', 'refresh_api_v1_auth_refresh_post', 'register_api_v1_auth_register_post', 'login_api_v1_auth_token_post', 'list_cards_api_v1_cards_get', 'delete_card_api_v1_cards__card_id__delete', 'get_card_api_v1_cards__card_id__get', 'patch_card_api_v1_cards__card_id__patch', 'list_decks_api_v1_decks_get', 'create_deck_api_v1_decks_post', 'delete_deck_api_v1_decks__deck_id__delete', 'get_deck_api_v1_decks__deck_id__get', 'patch_deck_api_v1_decks__deck_id__patch', 'list_deck_cards_api_v1_decks__deck_id__cards_get', 'create_card_api_v1_decks__deck_id__cards_post', 'list_decks_api_v2_decks_get', 'create_deck_api_v2_decks_post', 'delete_deck_api_v2_decks__deck_id__delete', 'get_deck_api_v2_decks__deck_id__get', 'patch_deck_api_v2_decks__deck_id__patch', 'slow_async_async_get', 'make_hash_hash_get', 'make_hash_thread_hash_thread_get', 'health_health_get', 'healthz_healthz_get', 'slow_sync_sync_get']
успіх без схеми: 0

$ uv run python -m scripts.spec_audit   # ПІСЛЯ
операцій: 26
лише 200/201/422: []
без description: []
успіх без схеми: 0
```

До роботи «лише 200/201/422» обіцяли службові маршрути, а описів не мала жодна з 32 операцій. Коди відмов
API-маршрутів були в документі ще з ЛР3/ЛР6 (`responses=codes(...)` зі схемою `Problem`). Цієї роботи
додано 400 «тіло не розбирається» на всіх маршрутах з тілом — знахідка schemathesis (розділ 7).
Зворотну перевірку (кожен описаний код відтворюється запитом) робить
`tests/test_errors.py::test_every_error_is_problem_json` і перехресні тести ЛР5.

## 5. Приклади з документа в curl

Поля всіх вхідних моделей (`Register`, `RefreshIn`, `DeckCreate`, `DeckUpdate`, `DeckCreateV2`,
`DeckUpdateV2`, `CardCreate`, `CardUpdate`, `AttemptCreate`) описані через `Field(description=...)`; межі
(`min_length`, `ge`/`le`) стоять у тих самих `Field`, тож видні в документі.

Приклад на кожну схему тіла (`json_schema_extra`), названі приклади — на `POST /api/v2/decks` («Звичайна
колода», «Лише повторення») і `POST /api/v1/attempts` («Правильна», «Помилка»). Три приклади взято зі
`spec.json` скриптом, без правок ([examples_curl.txt](evidence/examples_curl.txt)):

```text
# порожня база flashcards_ev після alembic upgrade head; приклади взято зі spec.json без правок
$ curl -s -w '\n%{http_code}\n' -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' -d '{"email": "ann@example.com", "password": "correct horse battery"}'
{"id":4,"email":"ann@example.com","role":"user","created_at":"2026-12-16T21:03:52.521615Z"}
201

# T=access_token з POST /api/v1/auth/token
$ curl -s -w '\n%{http_code}\n' -X POST localhost:8000/api/v2/decks -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"limits": {"daily_goal": 40, "new_per_day": 10}, "title": "Англійська B1"}'
{"id":1,"owner_id":4,"title":"Англійська B1","description":"","limits":{"daily_goal":40,"new_per_day":10},"settings":{},"archived_at":null,"card_slots":500,"created_at":"2026-12-16T21:03:53.441621Z"}
201

$ curl -s -w '\n%{http_code}\n' -X POST localhost:8000/api/v1/decks/1/cards -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"back": "бігти", "front": "correr"}'
{"id":1,"deck_id":1,"front":"correr","back":"бігти"}
201

```

Правити не довелося нічого. Протокол перезнято на порожній базі: `$T` у подвійних лапках, тож токен справді підставлено. Приклад `AttemptCreate` (`card_id: 1`) без правки дає 404 для нового
користувача, бо картка 1 чужа: ідентифікатор власної картки статичним прикладом не задати. Тому для curl
взято приклади, які від стану не залежать.

[tests/test_examples.py](../../tests/test_examples.py) проганяє кожен приклад через його модель і падає на
схемі без прикладу. Навмисна поломка ([examples_break.txt](evidence/examples_break.txt)):

```text
# навмисна поломка: приклад DeckUpdate {"new_per_day": 800} при межі le=100
$ uv run pytest -q tests/test_examples.py
E             Input should be less than or equal to 100 [type=less_than_equal, input_value=800, input_type=int]
FAILED tests/test_examples.py::test_model_examples_pass_own_schema[DeckUpdate]
1 failed, 10 passed in 0.95s
```

## 6. Тести і доказ роботи тесту на дрейф

```text
$ uv run pytest -q
131 passed in 16.71s

$ uv run pytest -v tests/test_examples.py tests/test_spec_drift.py tests/test_openapi_compat.py tests/test_errors.py
tests/test_examples.py::test_model_examples_pass_own_schema[Register] PASSED [  3%]
tests/test_examples.py::test_model_examples_pass_own_schema[RefreshIn] PASSED [  6%]
tests/test_examples.py::test_model_examples_pass_own_schema[DeckCreate] PASSED [  9%]
tests/test_examples.py::test_model_examples_pass_own_schema[DeckUpdate] PASSED [ 12%]
tests/test_examples.py::test_model_examples_pass_own_schema[DeckCreateV2] PASSED [ 15%]
tests/test_examples.py::test_model_examples_pass_own_schema[DeckUpdateV2] PASSED [ 18%]
tests/test_examples.py::test_model_examples_pass_own_schema[CardCreate] PASSED [ 21%]
tests/test_examples.py::test_model_examples_pass_own_schema[CardUpdate] PASSED [ 24%]
tests/test_examples.py::test_model_examples_pass_own_schema[AttemptCreate] PASSED [ 27%]
tests/test_examples.py::test_named_examples_exist_on_two_routes_and_pass PASSED [ 30%]
tests/test_examples.py::test_every_request_body_schema_is_covered PASSED [ 33%]
tests/test_spec_drift.py::test_openapi_not_changed_silently PASSED       [ 36%]
tests/test_openapi_compat.py::test_no_breaking_changes_against_snapshot PASSED [ 39%]
tests/test_openapi_compat.py::test_checker_catches_each_sign_and_allows_optional_field PASSED [ 42%]
tests/test_errors.py::test_request_id_kept_or_generated PASSED           [ 45%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks/abc-headers0-None-422-validation] PASSED [ 48%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/nowhere-headers1-None-404-not-found] PASSED [ 51%]
tests/test_errors.py::test_every_error_is_problem_json[DELETE-/health-headers2-None-405-method-not-allowed] PASSED [ 54%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks-headers3-None-401-unauthorized] PASSED [ 57%]
tests/test_errors.py::test_every_error_is_problem_json[DELETE-/api/v1/admin/decks/1-headers4-None-403-forbidden] PASSED [ 60%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks/999999-headers5-None-404-not-found] PASSED [ 63%]
tests/test_errors.py::test_every_error_is_problem_json[PATCH-/api/v1/decks/1-headers6-body6-400-empty-update] PASSED [ 66%]
tests/test_errors.py::test_validation_lists_bad_fields PASSED            [ 69%]
tests/test_errors.py::test_rule_409_carries_own_fields PASSED            [ 72%]
tests/test_errors.py::test_crash_is_500_without_traceback PASSED         [ 75%]
tests/test_errors.py::test_db_down_is_503_with_retry_after PASSED        [ 78%]
tests/test_errors.py::test_file_error_in_code_stays_500 PASSED           [ 81%]
tests/test_errors.py::test_lab1_routes_only_for_admin PASSED             [ 84%]
tests/test_errors.py::test_unstorable_input_is_422_not_500[nul] PASSED   [ 87%]
tests/test_errors.py::test_unstorable_input_is_422_not_500[lone-surrogate] PASSED [ 90%]
tests/test_errors.py::test_unstorable_input_is_422_not_500[nan] PASSED   [ 93%]
tests/test_errors.py::test_unstorable_input_is_422_not_500[nul-key] PASSED [ 96%]
tests/test_errors.py::test_unix_time_is_not_a_date PASSED                [100%]
============================= 35 passed in 2.67s ==============================
```

[tests/test_spec_drift.py](../../tests/test_spec_drift.py) порівнює `app.openapi()` зі збереженим `spec.json`
і сам його не змінює. Навмисна зміна — `CardPublic.back` перейменовано на `answer`
([drift.txt](evidence/drift.txt)):

```text
# навмисна зміна контракту: у CardPublic поле back перейменовано на answer
$ uv run pytest -q tests/test_spec_drift.py
            "Контракт API змінився, а spec.json — ні. Перевір, чи зміна сумісна "
E       AssertionError: Контракт API змінився, а spec.json — ні. Перевір, чи зміна сумісна (tests/test_openapi_compat.py), онови еталон: `uv run python -m scripts.dump_spec`, підніми info.version у app/docs.py і допиши рядок у docs/CHANGELOG.md.
tests\test_spec_drift.py:12: AssertionError
1 failed in 0.98s
$ git status --short spec.json   # еталон тест не чіпав (порожньо)

# зміну скасовано
$ uv run pytest -q tests/test_spec_drift.py
1 passed in 0.55s
```

Поруч працює тест несумісності з ЛР6 (`tests/test_openapi_compat.py`). Дрейф ловить будь-яку зміну, а
несумісність — лише ознаки поломки клієнта. Під час роботи він двічі вимагав свідомого рішення: зникли
службові маршрути та звузилися поля PATCH (`string|null → string`). Обидва рази еталон оновлено командою й
записано в [docs/CHANGELOG.md](../../docs/CHANGELOG.md).

## 7. Прогін генератора запитів (schemathesis)

Сервер на :8000 з робочою базою (seed з ЛР4, плюс користувач `fuzz@example.com` з трьома колодами). Токен
передається заголовком, `--max-examples 20`, `--checks all`, однаковий seed для обох прогонів.

| | Прогін 1 (до виправлень) | Прогін 2 (після) |
|---|---|---|
| Випадків | 1846 згенеровано, 17 унікальних збоїв | 1844 згенеровано, 5 збоїв |
| Час | 2 хв 47 с (152.8 с за звітом schemathesis) | 142 с (138.2 с за звітом) |
| 5xx | 1 (ST101) | 0 |
| Розподіл кодів (HAR, 1880 запитів) | — | 200: 295, 201: 47, 204: 80, 400: 21, 401: 59, 403: 72, 404: 186, 405: 102, 409: 106, 422: 912 |
| Частка 401 | — | **3.1 %** |

Знайдені дефекти й рішення ([schemathesis_1.txt](evidence/schemathesis_1.txt),
[schemathesis_2.txt](evidence/schemathesis_2.txt)):

| Дефект | Ознака | Рішення |
|---|---|---|
| `\u0000`, самотні сурогати в рядках, `NaN` у `settings` → **500** | ST101 на `POST /api/v2/decks` | **код**: валідатор `storable` (рядок, який база може зберегти), `allow_inf_nan=False` → 422; обробник 422 очищує `input`, бо сам падав на сурогаті |
| `created_after=0.5` приймався як unix-час | ST201 | **код**: лише дата-час ISO 8601 |
| PATCH з `null` відхилявся, а схема дозволяла `null` | ST202 | **документ**: поля PATCH без `null` (`SkipJsonSchema[None]`) |
| PATCH `{}` → 400, а схема дозволяла порожній об'єкт | ST202 | **документ**: `minProperties: 1` |
| Тіло, що не розбирається → 400, кода немає в документі | ST103 на 6 операціях | **документ**: 400 на всіх маршрутах з тілом, таблиця контракту оновлена (21/21) |
| `new_per_day > daily_goal` → 422 при схемно-валідному тілі | ST202 (4 у прогоні 2) | **свідомо лишено**: перехресне правило полів JSON Schema не виражає; воно описане в `description` операцій |
| `\u0000` у пошті → 422, хоча `pattern` дозволяє | ST202 (1 у прогоні 2) | **свідомо лишено**: заборону самотніх сурогатів схемою не виразити; правило в описі API |

Попередження, що лишились: `POST /auth/refresh` дає лише 401 (випадковий токен), `/admin` — лише 403
(токен звичайного користувача), `POST /attempts` — 404 (випадкові `card_id`), `POST /auth/token` —
переважно 422 (випадковий `grant_type`). Це очікувана поведінка, а не дефекти.

## 8. Згенерований клієнт і приймальний сценарій

`uvx openapi-python-client generate --path spec.json --output-path gen/flashcards-client --meta uv --config openapi-client.yml`.
Каталог `gen/` — у `.gitignore`, клієнт руками не правиться. Назву пакета (`flashcards_client`) задає
[openapi-client.yml](../../openapi-client.yml), версію (`1.7.0`) — `info.version`. Тонкий власний шар —
[examples/consumer/sdk.py](../../examples/consumer/sdk.py): повтор на 503 за `Retry-After` і
`ConflictError` на 409. Сценарій — [examples/consumer/scenario.py](../../examples/consumer/scenario.py).

```text
$ uvx openapi-python-client generate --path spec.json --output-path gen/flashcards-client --meta uv --config openapi-client.yml
Generating gen\flashcards-client   (без попереджень)

$ grep -rl "Response\[Any" gen/flashcards-client/flashcards_client/api   # Any лише у 204 без тіла
api/admin/admin_remove_card.py
api/admin/admin_remove_deck.py
api/auth/auth_logout.py
api/cards/cards_remove.py
api/decks/decks_remove.py
api/decks_v2/decks_v2_remove.py

$ uv init consumer && uv add ../gen/flashcards-client   # окремий порожній проєкт поза репозиторієм
$ uv run python -c 'import flashcards_client.api as a, pkgutil; print([m.name for m in pkgutil.iter_modules(a.__path__)])'
['admin', 'attempts', 'auth', 'cards', 'decks', 'decks_v2']
$ uv run python scenario.py http://localhost:8000
1. зареєстровано: reader-5a1a0e@example.com роль user
2. вхід: token_type bearer expires_in 900
3. колода: 429 Іспанська A1 ліміти 30 / 5 місць 500
4. картка: 7268 correr -> бігти
5. дубль картки -> ConflictError: https://flashcards.example/problems/duplicate: у колоді вже є картка з таким питанням
6. відповідь: 72038 повтор з тим самим Idempotency-Key -> 72038
7. журнал спроб: total 1 [(7268, True, 2300)]
```

Генератор не дав жодного попередження. Модулі названі тегами, функції — за правилом operationId. Тип
`Any` лишився лише у шести DELETE з відповіддю 204: тіла там немає, і генератор повертає `cast(Any, None)`.
Решта функцій типізовані (`DeckV2 | Problem`, `PageAttemptPublic | Problem`). Сценарій виконався з першого
запуску.

**Висновок.** Найгіршим місцем документа виявилась не структура, а **межі вхідних даних, яких документ
не обіцяв**. Схема казала «рядок до 100 символів», а база не приймала `\u0000`, і відповідь була 500.
Схема казала «поле може бути `null`», а сервіс завжди відповідав 422. Схема мовчала про 400 на битий JSON.
У клієнті це видно за однією ознакою: тип параметра дозволяє значення, яке сервер гарантовано відхиляє.
Клієнт, згенерований з документа до виправлень, мав би поля PATCH типу `None | str | Unset`, тобто `null`
дозволено, хоча сервер його не приймав. Код клієнта, написаний строго за типами, отримав би відмову там,
де документ обіцяв успіх. Знайшов це не мій погляд на документ (у `review.md` таких питань немає), а
генератор запитів, який читав схему буквально. Друга ознака видна одразу після генерації: назва моделі
форми входу `BodyAuthLogin` походить від FastAPI, а не від мене. Це наступна дрібна доробка документа
(через `Form`-модель з власною назвою).

## Скріншоти

![Swagger UI `/docs`: `info.version` 1.7.0 і `OAS 3.1` окремо, опис «Почніть тут», `servers`, теги з описами в порядку читання, розділу `default` немає](screenshots/docs_overview.png)

*Swagger UI `/docs`: `info.version` 1.7.0 і `OAS 3.1` окремо, опис «Почніть тут», `servers`, теги з описами в порядку читання, розділу `default` немає.*

![Заголовок тега `auth` з описом і `summary` кожної операції замість назв функцій](screenshots/docs_tag_auth.png)

*Заголовок тега `auth` з описом і `summary` кожної операції замість назв функцій.*

![`POST /api/v2/decks`: `description`, названий приклад «Звичайна колода», коди 201/400/401/409/422 зі схемою `Problem`](screenshots/swagger_decks_v2_create.png)

*`POST /api/v2/decks`: `description`, названий приклад «Звичайна колода», коди 201/400/401/409/422 зі схемою `Problem`.*

![`POST /api/v1/attempts`: названі приклади «Правильна» і «Помилка», `Idempotency-Key`, коди відповідей](screenshots/swagger_attempts_create.png)

*`POST /api/v1/attempts`: названі приклади «Правильна» і «Помилка», `Idempotency-Key`, коди відповідей.*

![`GET /api/v2/decks`: `limit` з `maximum: 100`, `offset`, опис `sort` і сортування за замовчуванням](screenshots/swagger_decks_list_limit.png)

*`GET /api/v2/decks`: `limit` з `maximum: 100`, `offset`, опис `sort` і сортування за замовчуванням.*

![Приклад із документа без правок виконано в Swagger UI: 201 (curl видно у відповіді)](screenshots/swagger_register_example_201.png)

*Приклад із документа без правок виконано в Swagger UI: 201 (curl видно у відповіді).*

![Схема `DeckCreateV2`: межі `[1, 100] characters`, описи полів, приклад, `forbidden` для зайвих полів](screenshots/swagger_schema_DeckCreateV2.png)

*Схема `DeckCreateV2`: межі `[1, 100] characters`, описи полів, приклад, `forbidden` для зайвих полів.*

![Схема єдиного формату помилки `Problem`, що стоїть у кожній відповіді 4xx](screenshots/swagger_schema_Problem.png)

*Схема єдиного формату помилки `Problem`, що стоїть у кожній відповіді 4xx.*

![Кроки 1–4: стабільний знімок (порожній diff), 26 operationId, без `__` і `api_v`, версія, `servers`, теги, `limit` maximum 100, `/healthz` 200 поза документом](screenshots/steps_check.png)

*Кроки 1–4: стабільний знімок (порожній diff), 26 operationId, без `__` і `api_v`, версія, `servers`, теги, `limit` maximum 100, `/healthz` 200 поза документом.*

![Кроки 4–5: `?limit=1000` дає 422; 401, 404, 400, 403, 409, 422 відтворено запитами, тіло має `type`, `title`, `status`, `detail`](screenshots/error_codes.png)

*Кроки 4–5: `?limit=1000` дає 422; 401, 404, 400, 403, 409, 422 відтворено запитами, тіло має `type`, `title`, `status`, `detail`.*

![400 лише на битий UTF-8; хибний JSON дає 422 (застереження)](screenshots/body_400.png)

*400 лише на битий UTF-8; хибний JSON дає 422 (застереження).*

![Крок 5: аудит `spec_audit` ДО і ПІСЛЯ роботи](screenshots/spec_audit.png)

*Крок 5: аудит `spec_audit` ДО і ПІСЛЯ роботи.*

![Крок 6: три приклади зі `spec.json` у curl без правок, усі 201](screenshots/examples_curl.png)

*Крок 6: три приклади зі `spec.json` у curl без правок, усі 201.*

![Крок 6: навмисна поломка прикладу, тест валідності падає](screenshots/examples_break.png)

*Крок 6: навмисна поломка прикладу, тест валідності падає.*

![Крок 7: тест дрейфу падає на зміні контракту з текстом-інструкцією, еталон не змінено, після скасування проходить](screenshots/drift.png)

*Крок 7: тест дрейфу падає на зміні контракту з текстом-інструкцією, еталон не змінено, після скасування проходить.*

![Крок 7: `pytest -v` по тестах прикладів, дрейфу, сумісності й помилок](screenshots/pytest.png)

*Крок 7: `pytest -v` по тестах прикладів, дрейфу, сумісності й помилок.*

![Перезапуск 17.12.2026: 131 passed, ruff, mypy, аудит документа порожній](screenshots/checks_now.png)

*Перезапуск 17.12.2026: 131 passed, ruff, mypy, аудит документа порожній.*

![Крок 7: прогін генератора запитів ДО виправлень](screenshots/schemathesis_1.png)

*Крок 7: прогін генератора запитів ДО виправлень.*

![Крок 7: прогін ПІСЛЯ виправлень, розподіл кодів, 401 — 3.1 %](screenshots/schemathesis_2.png)

*Крок 7: прогін ПІСЛЯ виправлень, розподіл кодів, 401 — 3.1 %.*

![Крок 8: генерація клієнта без попереджень, `Any` лише в DELETE з 204](screenshots/client.png)

*Крок 8: генерація клієнта без попереджень, `Any` лише в DELETE з 204.*

![Крок 8: клієнт зі `spec.json` у чистому проєкті, модулі за тегами, приймальний сценарій (перезапуск 17.12.2026)](screenshots/acceptance_run.png)

*Крок 8: клієнт зі `spec.json` у чистому проєкті, модулі за тегами, приймальний сценарій (перезапуск 17.12.2026).*

