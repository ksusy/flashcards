# Звіт до ЛР6. Помилки problem+json і версіонування API

- Дисципліна: Технології серверного програмування та API
- Робота: лабораторна робота 6. Єдиний формат помилок і зміна контракту без поломки клієнтів
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Репозиторій: https://github.com/ksusy/flashcards, гілка
  [`lab-06`](https://github.com/ksusy/flashcards/tree/lab-06) (у методичці — `lab-06-errors`). Зміни цієї
  роботи: https://github.com/ksusy/flashcards/compare/lab-05...lab-06.
- Запуск: `uv sync`, `make run` (тепер з `--log-config logging.json`: `rid` у кожному рядку журналу).

Умови протоколів. Робоча база `flashcards` уже має схему ЛР10, а для перевірки «зупинити базу» не можна
зупиняти спільний контейнер. Тому всі протоколи знято на тимчасовому контейнері PostgreSQL 17 `l6db`
(порт 5441, `DATABASE_URL=postgresql+asyncpg://app:app@localhost:5441/flashcards`, міграції гілки). Сервер —
`uv run uvicorn scripts.boom_app:app --port 8000 --log-config logging.json > srv8000.log 2>&1`:
[scripts/boom_app.py](../../scripts/boom_app.py) — це `app.main` плюс тимчасовий маршрут `/boom`. `srv8000.log`
у протоколах — журнал саме цього запуску. Час у журналі місцевий (UTC+1), заголовок `date` — GMT, тому вони
різняться на годину. Тіла відповідей у протоколах — сирий вивід curl, без форматування.

## 0. Мета, умови й технології

**Мета.** Зробити помилки сервісу передбачуваними (один формат `application/problem+json`, RFC 9457) і змінити
API, не ламаючи клієнтів (сумісна зміна у v1, v2 для одного ресурсу, план виведення v1).

**Вхід.** Сервіс після ЛР5 (автентифікація й ролі) із трьома (насправді чотирма, розділ 9) форматами помилки:
рядки `HTTPException`, `{"detail": [...]}` від валідації, `text/plain` на необроблений виняток, власний JSON
`/healthz`. **Вихід.** Один формат problem+json на всі 4xx і 5xx, чотири обробники, `X-Request-ID` у відповіді,
`instance` і журналі, еталон OpenAPI з тестом несумісності, `v2` колод, `Deprecation`/`Sunset`, 410 після дати.

**Технології.** Python 3.12, FastAPI (обробники винятків, `responses`, `deprecated`), Pydantic v2
(`ConfigDict(extra="allow")`/`"ignore"`), SQLAlchemy 2 + asyncpg, PostgreSQL 17 у docker, pytest + httpx
(`ASGITransport(raise_app_exceptions=False)`), ruff, mypy, uv, Swagger UI для знімків.

**Умова методички → виконано → доказ.**

| Умова методички | Виконано | Доказ |
|---|---|---|
| Крок 1. Каталог 6-8 видів помилок у `docs/errors.md`, стабільні `type` без змінних частин, `errors_base_uri` у налаштуваннях | так; видів 14, а не 6-8 (до каталогу увійшли 401/403/404/405/410/400 з попередніх лаб) | розд. 2; `docs/errors.md` |
| Крок 2. `Problem` (5 полів, `extra="allow"`), `problem()`, тест без застосунку; без `extra="allow"` тест червоний | так (`2 passed` у `test_problem.py`) | розд. 8; [evidence/problem_extra.txt](evidence/problem_extra.txt); скрін `problem_extra.png`, `pytest.png` |
| Крок 3. `AppError` і нащадки за каталогом; `grep HTTPException app/` порожній, крім обробника | так (12 нащадків, `HTTPException` лише в `main.py`) | розд. 2; [evidence/lint.txt](evidence/lint.txt); `lint.png` |
| Крок 4. `X-Request-ID`: згенерований/збережений, `instance`, журнал | так (`probe-42` в заголовку, `instance` і журналі) | розд. 4; [evidence/crash.txt](evidence/crash.txt); `crash.png` |
| Крок 5. Чотири обробники; 422/404/500 problem+json; без `Traceback` у тілі, трасування в журналі | так | розд. 4; `crash.png`, `errors_after.png` |
| Крок 5. 409 із власними полями; 503 з `Retry-After` при зупиненій базі, не 500 | так | розд. 3; `swagger_409_*.png`, `swagger_503_healthz.png`, `db_down.png` |
| Крок 6. `responses` з `Problem` у `/docs`; еталон; тест трьох ознак несумісності; навмисна поломка | так, еталон — `docs/openapi.json`, а не `tests/openapi_snapshot.json` (застереження: той самий файл, дубль не потрібен) | розд. 5; `docs_post_decks_responses.png`, `compat_break.png` |
| Крок 7. Одна сумісна зміна у v1, тест зі старими очікуваннями (`extra="ignore"`), дві несумісні зміни не зроблено | так | розд. 6; `compat_change.png` |
| Крок 7. «Старі тести без правок», «рівно один доданий рядок у `git diff`» | застереження: два старі тести послаблено, доданих рядків 24 (відформатований JSON, два місця) | розд. 6 |
| Крок 8. v2 з несумісною зміною; v1 `deprecated=True`, `Deprecation`, `Sunset` у HTTP-даті; v1 = перетворювач над спільним сервісом | так | розд. 7; `swagger_v1_headers.png`, `swagger_v2_*.png`, `docs_overview.png`, `versions.png` |
| Крок 8. Після дати 410 з `successor` і посиланням на документацію, v2 працює; план виведення з п'яти пунктів | так | розд. 7; `swagger_v1_410.png`, `swagger_v2_after_sunset.png`, `versions_410.png` |
| Індивідуальне. Модель, функція, ієрархія, чотири обробники, ідентифікатор випадку | так | розд. 2-4 |
| Індивідуальне. 422, 409, 503 різні; 409 мінімум двох видів із власними полями | так: `duplicate` (`field`), `deck-archived` (`deck_id`), `no-card-slots`, `goal-exceeded` | розд. 3 |
| Індивідуальне. Мінімум 10 тестів, 6 на шлях помилки (тип вмісту, `type`, без трасування, `errors`, `Retry-After`, несумісна схема) | так: 23 тести файлів ЛР6, 110 усього | розд. 8; `pytest.png` |
| Завершальний `pytest -q`: «18 passed» | застереження: у проєкті вже було більше тестів, зараз 110 passed; шлях помилки покрито з надлишком | розд. 8 |
| Обхід усіх маршрутів хибними запитами не дає відповіді поза problem+json | так для перевірених 12 випадків | розд. 4; `errors_after.png` |
| Звіт: каталог, три відповіді, обробники й рядок журналу, сумісна зміна й тест, план виведення, pytest і тести шляху помилки, висновок | так | розд. 2, 3, 4, 6, 7, 8, 9 |

**Питання вхідного контролю (коротко).**

1. Тип `application/problem+json`: за ним клієнт відрізняє формат помилки від довільного JSON і вибирає розбір;
   з `application/json` те саме тіло нічого не обіцяє.
2. П'ять полів: `type`, `title`, `status`, `detail`, `instance`; код клієнта дивиться на `type`.
3. `title` однаковий для виду помилки (його можна перекласти й порахувати); змінні дані (номер, кількість)
   живуть у `detail` і власних полях.
4. Хибне тіло — 422, порушене бізнес-правило — 409, недоступна база — 503.
5. Обробники: `AppError`/власні винятки, `RequestValidationError`, `StarletteHTTPException`, `Exception`. Без
   обробника на `Exception` клієнт отримає `500 text/plain` «Internal Server Error».
6. Сумісні: нове необов'язкове поле у відповіді, новий необов'язковий параметр. Несумісні: зникнення чи
   перейменування поля, зміна типу. Критерій: чи зламається клієнт, написаний під стару схему.
7. `Deprecation: true` — маршрут застарілий; `Sunset` — HTTP-дата вимкнення. Після дати — 410 Gone.

## 1. Коміти

| Коміт | Що |
|---|---|
| [`b9b02c2`](https://github.com/ksusy/flashcards/commit/b9b02c2) | чекліст, каталог `docs/errors.md`, `errors_base_uri` |
| [`68edd7d`](https://github.com/ksusy/flashcards/commit/68edd7d) | `Problem` і `problem()`, тест без застосунку |
| [`f49f8d9`](https://github.com/ksusy/flashcards/commit/f49f8d9) | ієрархія `AppError` за каталогом; обмеження бази → вид помилки; жодного `HTTPException` у маршрутах |
| [`84ae4bf`](https://github.com/ksusy/flashcards/commit/84ae4bf) | X-Request-ID: проміжний обробник, `instance`, `rid` у кожному записі журналу |
| [`2510e8d`](https://github.com/ksusy/flashcards/commit/2510e8d) | тест однакової відмови входу порівнює тіло без `instance` (див. розділ 6) |
| [`717bc09`](https://github.com/ksusy/flashcards/commit/717bc09) | чотири обробники, 503 з `Retry-After`, тести шляху помилки |
| [`d5c67b3`](https://github.com/ksusy/flashcards/commit/d5c67b3) | помилки в специфікації як problem+json, еталон `docs/openapi.json`, тест несумісності |
| [`c83ab61`](https://github.com/ksusy/flashcards/commit/c83ab61) | сумісна зміна у v1 (`archived_at`), тест старого клієнта |
| [`4ca9328`](https://github.com/ksusy/flashcards/commit/4ca9328) | v2 колод, v1 `deprecated`, `Deprecation`/`Sunset`/`Link`, 410 після дати |
| [`43ead91`](https://github.com/ksusy/flashcards/commit/43ead91) | рев'ю: 503 лише на збої з'єднання з базою |
| [`18fe5c9`](https://github.com/ksusy/flashcards/commit/18fe5c9) | 410 з полем `docs` — посиланням на документацію переходу |
| [`c5c4193`](https://github.com/ksusy/flashcards/commit/c5c4193) | злиття `lab-05` (виправлення ЛР3–ЛР5); у контракті — межі v1 колод та інструкція переходу |

## 2. Каталог видів помилок

[docs/errors.md](../../docs/errors.md). Ієрархія [app/core/errors.py](../../app/core/errors.py) повторює його
рядок у рядок, крім `validation`: цей вид не має класу, його формує обробник `RequestValidationError`. Разом:
базовий `AppError` (вид `internal`) і 12 нащадків — 13 класів на 14 рядків. Клас знає лише хвіст `type`, повну
адресу складає обробник із `errors_base_uri`. Винятки лежать в `app/core`, а не в `app/errors.py`, бо їх
кидають сервіси й репозиторії, а тим заборонено імпортувати FastAPI (тест `tests/test_layers.py`). Модель
`Problem`, функція `problem()` і `app_error()` — у [app/errors.py](../../app/errors.py), поруч з API.

| Хвіст `type` | Код | `title` | Власні поля | Гілка клієнтського коду |
|---|---|---|---|---|
| `validation` | 422 | Запит не пройшов перевірку | `errors` — перелік хибних полів | підсвітити поля форми з `errors[].loc` |
| `empty-update` | 400 | Порожня зміна | — | не надсилати PATCH без змінених полів (помилка клієнта) |
| `unauthorized` | 401 | Потрібна автентифікація | — (заголовок `WWW-Authenticate: Bearer`) | оновити access через refresh, інакше — екран входу |
| `forbidden` | 403 | Недостатньо прав | `required_role` | сховати дію в інтерфейсі |
| `not-found` | 404 | Ресурс не знайдено | — | прибрати об'єкт із локального кешу, повернутися до списку |
| `method-not-allowed` | 405 | Метод не підтримується | — | помилка інтеграції: лише в журнал клієнта |
| `duplicate` | 409 | Такий об'єкт уже існує | `field` — поле з унікальним значенням | показати «вже є» під полем `field` |
| `goal-exceeded` | 409 | Нових карток більше за ціль дня | `new_per_day`, `daily_goal` | підказати зменшити `new_per_day` до `daily_goal` |
| `deck-archived` | 409 | Колода в архіві | `deck_id` | запропонувати розархівувати колоду (PATCH `archived: false`) |
| `no-card-slots` | 409 | Ліміт карток у колоді вичерпано | `deck_id`, `limit` | запропонувати видалити старі картки або нову колоду |
| `idempotency-key-reused` | 409 | Ключ ідемпотентності вже використано | — | згенерувати новий ключ: старий застосовано до іншої відповіді |
| `gone` | 410 | Версію API вимкнено | `successor` — новий шлях, `docs` — документація переходу | перейти на `successor`, показати «оновіть застосунок» |
| `unavailable` | 503 | Сервіс тимчасово недоступний | — (заголовок `Retry-After`) | повторити через `Retry-After` секунд |
| `internal` | 500 | Внутрішня помилка | — (`detail`: «Випадок {id}») | показати id випадку для звернення в підтримку |

Усі хвости стабільні й без змінних частин; у кожного — своя гілка клієнтського коду. Поля `new_per_day` і
`daily_goal` у `goal-exceeded` дає перевірка в сервісі ([app/services/deck.py](../../app/services/deck.py)).
Запасний шлях через обмеження бази `ck_decks_new_within_goal`
([app/repositories/common.py:23](../../app/repositories/common.py)) значень не знає й віддає той самий вид без
них; до нього доходить лише гонка двох PATCH. Коди, яких немає в каталозі, обробник фреймворку віддає з
`type: about:blank` і фразою стану HTTP у `title`.

## 3. Три відповіді повним текстом

**422** — схема (перелік хибних полів у `errors`), **409** — бізнес-правило (власні поля), **503** — недоступна
база (`Retry-After`). Підготовку (токен, архівна колода, колода для дубля) і всі команди наведено в
[evidence/examples_422_409.txt](evidence/examples_422_409.txt) і [evidence/db_down.txt](evidence/db_down.txt):

```text
$ curl -si -X POST localhost:8000/api/v1/decks -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"title":"","daily_goal":0}'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 01:03:25 GMT
server: uvicorn
x-request-id: 5844ea286296
content-length: 492
content-type: application/problem+json
x-process-time: 12.4

{"type":"https://flashcards.example/problems/validation","title":"Запит не пройшов перевірку","status":422,"detail":"хибних полів: 2","instance":"urn:flashcards:case:5844ea286296","errors":[{"type":"string_too_short","loc":["body","title"],"msg":"String should have at least 1 character","input":"","ctx":{"min_length":1}},{"type":"greater_than_equal","loc":["body","daily_goal"],"msg":"Input should be greater than or equal to 1","input":0,"ctx":{"ge":1}}]}

$ curl -si -X POST localhost:8000/api/v1/decks/$A/cards -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"front":"q","back":"a"}'   # $A — колода «Архів 1» в архіві
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 01:03:25 GMT
server: uvicorn
x-request-id: 1c0f4fce6efa
content-length: 274
content-type: application/problem+json
x-process-time: 14.3

{"type":"https://flashcards.example/problems/deck-archived","title":"Колода в архіві","status":409,"detail":"колода 5 в архіві: картки й відповіді не змінюються","instance":"urn:flashcards:case:1c0f4fce6efa","deck_id":5}

$ curl -si -X POST localhost:8000/api/v1/decks -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"title":"архів 2"}'   # «Архів 2» уже є: дубль без огляду на регістр
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 01:03:25 GMT
server: uvicorn
x-request-id: e33a3d27260c
content-length: 243
content-type: application/problem+json
x-process-time: 13.8

{"type":"https://flashcards.example/problems/duplicate","title":"Такий об'єкт уже існує","status":409,"detail":"колода з такою назвою вже є","instance":"urn:flashcards:case:e33a3d27260c","field":"title"}
```

```text
$ docker stop l6db
l6db

$ curl -si -w '(time_total %{time_total}s)\n' -H 'X-Request-ID: db-down-1' -d 'username=petro@example.com&password=secret-123' localhost:8000/api/v1/auth/token
HTTP/1.1 503 Service Unavailable
date: Thu, 17 Dec 2026 01:04:13 GMT
server: uvicorn
retry-after: 5
x-request-id: db-down-1
content-length: 266
content-type: application/problem+json

{"type":"https://flashcards.example/problems/unavailable","title":"Сервіс тимчасово недоступний","status":503,"detail":"база даних недоступна, повторіть пізніше","instance":"urn:flashcards:case:db-down-1"}(time_total 0.276916s)

$ curl -si -H 'X-Request-ID: db-down-2' localhost:8000/healthz
HTTP/1.1 503 Service Unavailable
date: Thu, 17 Dec 2026 01:04:13 GMT
server: uvicorn
retry-after: 5
x-request-id: db-down-2
content-length: 244
content-type: application/problem+json
x-process-time: 2013.7

{"type":"https://flashcards.example/problems/unavailable","title":"Сервіс тимчасово недоступний","status":503,"detail":"немає з'єднання з базою даних","instance":"urn:flashcards:case:db-down-2"}
$ grep -E 'rid=db-down-(1|2) ' srv8000.log | grep -v '^ '
2026-12-17 02:04:13,663 WARNING:  rid=db-down-1 база недоступна rid=db-down-1: ConnectionError('unexpected connection_lost() call')
2026-12-17 02:04:13,663 INFO:     rid=db-down-1 127.0.0.1:60107 - "POST /api/v1/auth/token HTTP/1.1" 503 Service Unavailable
2026-12-17 02:04:13,664 ERROR:    rid=db-down-1 Exception in ASGI application
2026-12-17 02:04:16,086 INFO:     rid=db-down-2 127.0.0.1:60110 - "GET /healthz HTTP/1.1" 503 Service Unavailable
```

Що видно в протоколах:

- Відповідь обробника `Exception` (503 на вхід) не має `x-process-time`: вона формується поза проміжними
  обробниками, тому `X-Request-ID` ставить сама `problem()`. 503 від `/healthz` кидається як `AppError`
  всередині застосунку й проходить через проміжні обробники.
- `/healthz` чекає 2 с (`asyncio.timeout(2)` у перевірці бази), звідси `x-process-time: 2013.7`.
- Після 503 у журналі є ще рядок `ERROR … Exception in ASGI application` з трасуванням. Його пише Starlette:
  після обробника `Exception` вона знову піднімає виняток для сервера. Свій запис сервіс робить рівнем
  WARNING, але сповіщення, налаштоване на ERROR, спрацює й на 503. Це відоме обмеження, у цій роботі я його
  не змінювала.

До цієї роботи той самий вхід при зупиненій базі відповідав `500 text/plain` «Internal Server Error» за 0,28 с,
запит колекції — так само 500 за 0,25 с, а `/healthz` — `503 application/json` з тілом
`{"status":"degraded","db":"down"}` ([evidence/errors_before.txt](evidence/errors_before.txt)). Тепер усі три —
503 problem+json ([evidence/errors_after.txt](evidence/errors_after.txt)): вхід за 0,68 с, `/healthz` за 2,23 с,
а запит колекції — за 3,34 с. Останнє число — це `connect_args={"timeout": 3}` у
[app/core/db.py](../../app/core/db.py): з'єднання не відмовило одразу, а висіло, і тайм-аут обмежив очікування
трьома секундами. Без тайм-ауту драйвер чекав би довше. Коли сервер одразу відмовляє в з'єднанні, 503
приходить за частки секунди (0,28 с у db_down.txt).

## 4. Обробники й ідентифікатор випадку

[app/main.py](../../app/main.py), рівно чотири:

| Обробник | Що ловить |
|---|---|
| `on_app_error` → `AppError` | усі види каталогу, кинуті маршрутами, сервісами й репозиторіями (400, 401, 403, 404, 409, 410, 503 `/healthz`) |
| `on_invalid` → `RequestValidationError` | хибне тіло, параметри чи шлях → 422 `validation` з `errors` (через `jsonable_encoder`; пароль у `input` маскується) |
| `on_http` → `StarletteHTTPException` | те, що кидає сам фреймворк: невідомий шлях (404), метод (405, з `Allow`), відсутній токен від `OAuth2PasswordBearer` (401, з `WWW-Authenticate`); інші коди — `about:blank` |
| `on_crash` → `Exception` | `DB_DOWN` → 503 `unavailable` з `Retry-After` і записом WARNING; решта → журнал з повним трасуванням і `rid`, тіло 500 `internal` без подробиць |

Порушені обмеження бази (`IntegrityError`) окремого обробника не мають: `flush()` у
[app/repositories/common.py](../../app/repositories/common.py) перекладає ім'я обмеження у вид каталогу
(`duplicate`, `goal-exceeded`). Невідоме обмеження лишається винятком і стає 500.

Проміжний обробник `request_id` зберігає присланий `X-Request-ID`, якщо він безпечного вигляду
(`[A-Za-z0-9._-]{1,64}` — без переводу рядка в журнал), інакше генерує 12 hex-знаків. Він кладе id у
`request.state` і контекстну змінну та повертає заголовок. Фільтр `RequestIdFilter`
([app/core/logs.py](../../app/core/logs.py), [logging.json](../../logging.json)) додає `rid=` у кожен
запис — і застосунку, і журналу доступу uvicorn. У повідомленнях `on_crash` id стоїть ще й у самому тексті
(`… rid=boom-7`): так він є в записі й тоді, коли журнал налаштовано без `logging.json` (тести через `caplog`,
інший сервер). Тому в рядку з `logging.json` він видно двічі.

Протокол ([evidence/crash.txt](evidence/crash.txt), свіжий запуск сервера; повне трасування й рядок про
`boom-8` — там же):

```text
$ for u in /api/v1/decks/abc /api/v1/nowhere /boom; do curl -s -o /dev/null -w "GET $u %{http_code} %{content_type}\n" -H "Authorization: Bearer $T" localhost:8000$u; done
GET /api/v1/decks/abc 422 application/problem+json
GET /api/v1/nowhere 404 application/problem+json
GET /boom 500 application/problem+json

$ curl -si localhost:8000/api/v1/decks/999999 -H "Authorization: Bearer $T" | grep -i x-request-id   # id згенеровано
x-request-id: c8dc9f63e8a1

$ curl -si -H 'X-Request-ID: probe-42' localhost:8000/api/v1/decks/999999 -H "Authorization: Bearer $T" | grep -iE 'x-request-id|instance'
x-request-id: probe-42
{"type":"https://flashcards.example/problems/not-found","title":"Ресурс не знайдено","status":404,"detail":"колоду не знайдено","instance":"urn:flashcards:case:probe-42"}

$ grep -n probe-42 srv8000.log
333:2026-12-17 02:04:11,177 INFO:     rid=probe-42 v1_decks_call user=4 agent=curl/8.12.1 /api/v1/decks/999999
334:2026-12-17 02:04:11,181 INFO:     rid=probe-42 127.0.0.1:60100 - "GET /api/v1/decks/999999 HTTP/1.1" 404 Not Found

$ curl -si -H 'X-Request-ID: boom-7' localhost:8000/boom
HTTP/1.1 500 Internal Server Error
date: Thu, 17 Dec 2026 01:04:11 GMT
server: uvicorn
x-request-id: boom-7
content-length: 233
content-type: application/problem+json

{"type":"https://flashcards.example/problems/internal","title":"Внутрішня помилка","status":500,"detail":"Випадок boom-7: повідомте його підтримці","instance":"urn:flashcards:case:boom-7"}
$ grep -n -A4 'rid=boom-7 необроблений' srv8000.log   # початок трасування з тим самим id
335:2026-12-17 02:04:11,655 ERROR:    rid=boom-7 необроблений виняток rid=boom-7
336-  + Exception Group Traceback (most recent call last):
```

Трасування є в журналі (рядок 335 і далі, `rid=boom-7`), а в тілі його немає: `grep -c -E
'Traceback|ZeroDivision|site-packages'` по тілу відповіді дає 0. `instance` — `urn:flashcards:case:boom-7`, той
самий рядок, що в заголовку `x-request-id` і в журналі.

Обхід хибними запитами до й після — [evidence/errors_before.txt](evidence/errors_before.txt) (код гілки
`lab-05`) і [evidence/errors_after.txt](evidence/errors_after.txt) (`lab-06`), однакові команди, тіла повністю:

| Запит | До | Після |
|---|---|---|
| `GET /api/v1/decks/abc` (схема) | 422 `application/json`, `{"detail":[…]}` | 422 problem+json `validation` з `errors` |
| `GET /api/v1/nowhere` (шлях) | 404 `application/json` | 404 problem+json `not-found` |
| `DELETE /health` (метод) | 405 `application/json`, `allow: GET` | 405 problem+json `method-not-allowed`, `allow: GET` |
| `GET /api/v1/decks` без токена | 401 `application/json` | 401 problem+json `unauthorized` |
| `DELETE /api/v1/admin/decks/1` (роль) | 403 `application/json` | 403 problem+json `forbidden`, `required_role: admin` |
| `GET /api/v1/decks/999999` (немає) | 404 `application/json` | 404 problem+json `not-found` |
| `POST /api/v1/decks` дубль (правило) | 409 `application/json` | 409 problem+json `duplicate`, `field: title` |
| `PATCH /api/v1/decks/{id}` `{}` | 400 `application/json` | 400 problem+json `empty-update` |
| `POST /api/v1/decks` тіло-рядок | 422 `application/json` | 422 problem+json `validation` |
| вхід, база зупинена | 500 `text/plain` | 503 problem+json `unavailable` |
| колекція, база зупинена | 500 `text/plain` | 503 problem+json `unavailable` |
| `/healthz`, база зупинена | 503 `application/json` (свій формат) | 503 problem+json `unavailable` |

У `detail` трьох відповідей фреймворку (`Not Found`, `Method Not Allowed`, `Not authenticated`) лишився
англійський текст Starlette і FastAPI: `on_http` бере його з винятку. Клієнт реагує на `type`, а не на `detail`.

## 5. Еталон специфікації й тест несумісності

Коди помилок описані в `responses` кожного маршруту як `application/problem+json` зі схемою `Problem`.
Для 422 фреймворк підставляв власну схему `HTTPValidationError` (формат `{"detail": [...]}`), якого сервіс
більше не віддає. `openapi()` у `app/main.py` замінює її на `Problem`. Звірка таблиці контракту з OpenAPI:
21 маршрут `/api/v1`, усі `ok`, `DIFF` немає ([evidence/contract.txt](evidence/contract.txt)). Скрипт звіряє
лише `/api/v1`; v2 описано окремим розділом [docs/api-contract.md](../../docs/api-contract.md).

Еталон — `docs/openapi.json` (той самий файл, що з ЛР2 лежить у репозиторії; окремий
`tests/openapi_snapshot.json` дублював би його). Тест
[tests/test_openapi_compat.py](../../tests/test_openapi_compat.py) шукає три ознаки несумісності:

- зниклий маршрут або поле в будь-якій схемі;
- змінений тип поля;
- нове обов'язкове поле у схемі **тіла запиту**.

Нове поле у схемі відповіді — сумісне незалежно від того, чи воно в `required`: старий клієнт його не читає.
Тому `required` перевіряється лише в схемах тіла запиту. Навмисна поломка — `card_slots` у `DeckPublic`
перейменовано на `slots_left` ([evidence/compat_break.txt](evidence/compat_break.txt), там і повний вивід
pytest):

```text
$ uv run pytest -q -p no:warnings tests/test_openapi_compat.py
E       AssertionError: assert ['DeckListIte... поле зникло'] == []
E         Left contains 2 more items, first extra item: 'DeckListItem.card_slots: поле зникло'
1 failed, 1 passed in 0.89s

# назву повернуто
$ uv run pytest -q -p no:warnings tests/test_openapi_compat.py
2 passed in 0.53s
```

## 6. Сумісна зміна у v1

У відповідь колоди (`DeckPublic`, отже й елемент списку) додано необов'язкове поле
`archived_at: datetime | None = None` — дату архівації. Еталон після зміни: лише додані рядки
([evidence/compat_change.txt](evidence/compat_change.txt), знято в коміті `c83ab61`):

```text
$ git diff --stat docs/openapi.json   # еталон після сумісної зміни
 docs/openapi.json | 24 ++++++++++++++++++++++++
 1 file changed, 24 insertions(+)
$ git diff docs/openapi.json | grep -c "^-[^-]"   # видалених рядків
0
$ uv run pytest -q tests/test_compat_v1.py tests/test_openapi_compat.py
4 passed in 0.85s
```

Методичка чекає «рівно один доданий рядок»; у нас 24, бо `docs/openapi.json` відформатовано з відступами, і
опис одного поля займає 12 рядків (`anyOf` з датою і `null`), а поле з'явилося у двох схемах — `DeckPublic` і
`DeckListItem`. Видалених рядків 0.

Тест сумісності — клієнт, зібраний до зміни, читає відповідь моделлю з `extra="ignore"`
([tests/test_compat_v1.py](../../tests/test_compat_v1.py)):

```python
from datetime import datetime
from typing import Any

from httpx import AsyncClient
from pydantic import BaseModel, ConfigDict

from tests.conftest import ANN

DECKS = "/api/v1/decks"


class OldClientDeck(BaseModel):
    # колода очима клієнта, зібраного до ЛР6: незнайомі поля ігнорує, а не відкидає
    model_config = ConfigDict(extra="ignore")

    id: int
    owner_id: int
    title: str
    description: str
    daily_goal: int
    new_per_day: int
    settings: dict[str, Any]
    archived: bool
    card_slots: int
    created_at: datetime


async def test_old_client_still_reads_v1_deck(client: AsyncClient) -> None:
    created = await client.post(DECKS, json={"title": "Compat"}, headers=ANN)
    deck = OldClientDeck.model_validate(created.json())
    patched = await client.patch(f"{DECKS}/{deck.id}", json={"archived": True}, headers=ANN)
    old = OldClientDeck.model_validate(patched.json())
    assert (old.title, old.archived, old.daily_goal) == ("Compat", True, 20)
    listed = (await client.get(DECKS, headers=ANN)).json()["items"]
    assert [OldClientDeck.model_validate(d).id for d in listed] == [deck.id]


async def test_new_field_is_visible_to_new_clients(client: AsyncClient) -> None:
    created = (await client.post(DECKS, json={"title": "Compat"}, headers=ANN)).json()
    assert created["archived_at"] is None
    patched = await client.patch(f"{DECKS}/{created['id']}", json={"archived": True}, headers=ANN)
    assert datetime.fromisoformat(patched.json()["archived_at"])
```

**Свідоме відхилення від методички: два старі тести змінено.** Методичка вимагає, щоб старі тести проходили
без жодної правки. Два тести я змінила, і обидва порівнювали тіло «до байта»:

1. `test_create_returns_201_location_and_public_fields` (ЛР2) перевіряв **точний** набір полів
   (`set(body) == PUBLIC`), тобто поводився як клієнт з `extra="forbid"` — саме від такого клієнта методичка
   застерігає. Він забороняв будь-яке нове поле. У коміті `c83ab61` перевірку змінено на «усі обіцяні поля є»
   (`PUBLIC <= set(body)`).
2. Тест однакової відмови входу (ЛР5) порівнював тіла двох відмов цілком. Після появи `instance` тіла законно
   різняться id випадку, тож тест тепер порівнює всі поля, крім `instance` (коміт `2510e8d`).

Обидві правки послаблюють лише порівняння, а не обіцянку: жодне поле, на яке спирався старий клієнт, не зникло.
Сумісність для справжнього старого клієнта доводить окремий `OldClientDeck` вище.

Дві несумісні зміни, яких свідомо **не** зроблено у v1:

1. Ліміти дня (`daily_goal`, `new_per_day`) — вкладеним об'єктом `limits`. Зникають два поля верхнього рівня
   й змінюється форма тіла запиту. З'являється у **v2** (ця робота).
2. Прибрати `archived: bool` на користь `archived_at`. Зникає поле, на яке спирається будь-який
   клієнтський фільтр «архів». З'являється у **v2** (ця робота). У v1 `archived` лишається до вимкнення.

## 7. v2 колод і план виведення v1

[app/api/decks_v2.py](../../app/api/decks_v2.py): `/api/v2/decks` і `/api/v2/decks/{id}` — GET, POST, PATCH,
DELETE. Різниця з v1 лише у схемах `DeckV2`, `DeckCreateV2`, `DeckUpdateV2`
([app/schemas/deck.py](../../app/schemas/deck.py)): `DeckCreateV2.to_v1()` і `DeckUpdateV2.to_fields()`
перекладають форму. Обидві версії викликають той самий `DeckService`; власної логіки у v2 немає (тест
`test_v2_shape_and_shared_service` створює колоду через v2 і читає через v1). DELETE у v2, як і у v1, віддає
204 без тіла й без `Content-Type` (`response_class=Response`).

Роутер колод v1 — `deprecated=True` (у `/docs` перекреслений). Залежність `sunset` на рівні роутера ставить
`Deprecation: true`, `Sunset: Wed, 30 Jun 2027 23:59:59 GMT` (HTTP-дата) і
`Link: </api/v2/...>; rel="successor-version"`. Після дати `settings.v1_decks_sunset` (`V1_DECKS_SUNSET`)
відповідає 410 `gone` з полями `successor` (той самий шлях у v2) і `docs` — посиланням на розділ
[«Версія 2 колод (ЛР6)»](https://github.com/ksusy/flashcards/blob/lab-06/docs/api-contract.md#версія-2-колод-лр6)
контракту з інструкцією переходу. Застаріває лише роутер колод: `/api/v1/decks` і `/api/v1/decks/{id}`. Вкладені
`/api/v1/decks/{id}/cards` належать ресурсу карток, v2 їх не стосується, і заголовків `Deprecation`/`Sunset` вони
не мають. Протокол ([evidence/versions.txt](evidence/versions.txt),
[evidence/versions_410.txt](evidence/versions_410.txt)):

```text
$ curl -si -X POST localhost:8000/api/v2/decks -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"title":"Версії","limits":{"daily_goal":30,"new_per_day":5}}' | tee v2.txt
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 01:04:56 GMT
server: uvicorn
content-length: 197
content-type: application/json
location: /api/v2/decks/9
x-process-time: 74.2
x-request-id: 25cda88d3f80

{"id":9,"owner_id":4,"title":"Версії","description":"","limits":{"daily_goal":30,"new_per_day":5},"settings":{},"archived_at":null,"card_slots":500,"created_at":"2026-12-17T01:04:57.689745Z"}
$ curl -si localhost:8000/api/v1/decks/$V -H "Authorization: Bearer $T"   # та сама колода через v1
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 01:04:57 GMT
server: uvicorn
content-length: 203
content-type: application/json
deprecation: true
sunset: Wed, 30 Jun 2027 23:59:59 GMT
link: </api/v2/decks/9>; rel="successor-version"
x-process-time: 15.9
x-request-id: 3e1d04e5f8d1

{"title":"Версії","description":"","daily_goal":30,"new_per_day":5,"settings":{},"id":9,"owner_id":4,"archived":false,"card_slots":500,"created_at":"2026-12-17T01:04:57.689745Z","archived_at":null}
$ curl -si localhost:8000/api/v1/decks/$V/cards -H "Authorization: Bearer $T" | grep -icE '^(deprecation|sunset):'   # вкладені картки — ресурс карток, не застарівають
0

$ curl -si -X DELETE localhost:8000/api/v2/decks/$V -H "Authorization: Bearer $T"   # 204 без тіла й без content-type
HTTP/1.1 204 No Content
date: Thu, 17 Dec 2026 01:04:58 GMT
server: uvicorn
x-process-time: 16.8
x-request-id: 284a732bacfe

$ curl -s -o /dev/null -A 'demo-client/1.0' localhost:8000/api/v1/decks -H "Authorization: Bearer $T"   # другий клієнт v1 з іншим User-Agent
$ grep v1_decks_call srv8000.log | grep -o 'user=[^ ]* agent=[^ ]*' | sort | uniq -c   # звернення до v1 за клієнтами
      1 user=4 agent=curl/8.12.1
      1 user=4 agent=demo-client/1.0

# сервер перезапущено з V1_DECKS_SUNSET=2020-01-01T00:00:00Z (дата вимкнення в минулому)
$ curl -si localhost:8000/api/v1/decks/1 -H "Authorization: Bearer $T"
HTTP/1.1 410 Gone
date: Thu, 17 Dec 2026 01:05:10 GMT
server: uvicorn
x-request-id: ae4f7fa77b18
content-length: 375
content-type: application/problem+json
x-process-time: 24.8

{"type":"https://flashcards.example/problems/gone","title":"Версію API вимкнено","status":410,"detail":"/api/v1/decks вимкнено 2020-01-01; перейдіть на v2","instance":"urn:flashcards:case:ae4f7fa77b18","successor":"/api/v2/decks/1","docs":"https://github.com/ksusy/flashcards/blob/lab-06/docs/api-contract.md#версія-2-колод-лр6"}
$ curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/api/v1/decks -H "Authorization: Bearer $T" -H 'Content-Type: application/json' -d '{"title":"після дати"}'   # будь-який метод v1 колод
410

$ curl -s -o /dev/null -w '%{http_code}\n' localhost:8000/api/v2/decks/1 -H "Authorization: Bearer $T"
200
```

`demo-client/1.0` — User-Agent, заданий у команді через `-A`, щоб показати розбиття за клієнтами.

**План виведення v1 колод:**

1. **Дата вимкнення — 30.06.2027 23:59:59 UTC**, у трьох місцях: заголовок `Sunset`, `V1_DECKS_SUNSET` у
   налаштуваннях ([app/core/config.py](../../app/core/config.py)), розділ «Версія 2 колод» у
   [docs/api-contract.md](../../docs/api-contract.md).
2. **Метрика звернень — подія журналу `v1_decks_call`**: рядок на кожне звернення до v1 з `user` (id з
   токена), `agent` (User-Agent клієнта) і шляхом. Розбиття за клієнтами — групування за `user` і `agent`:
   `grep v1_decks_call srv8000.log | grep -o 'user=[^ ]* agent=[^ ]*' | sort | uniq -c` (вивід вище). User-Agent
   задає сам клієнт, тож для рішень надійніший `user`, а `agent` лише підказує версію застосунку.
3. **Строк на переїзд — до 30.06.2027.** Щомісяця той самий підрахунок; користувачам, які ще ходять у v1, —
   лист із посиланням на інструкцію переходу (поле `docs`, заголовок `Link: successor-version`).
4. **v1 уже зведено до перетворювача**: схеми v1 і v2, спільний `DeckService`. Виправлення правила
   робиться один раз і діє в обох версіях.
5. **Після дати** — 410 problem+json з `successor` і `docs` на `/api/v1/decks` і `/api/v1/decks/{id}` для
   будь-якого методу, не 404 і не мовчазне видалення. Через ще один реліз прибираються схеми v1 і роутер
   `app/api/decks.py`.

## 8. Тести

```text
$ uv run pytest -q -p no:warnings   # -p no:warnings: без попередження httpx/starlette про застарілий TestClient
........................................................................ [ 65%]
......................................                                   [100%]
110 passed in 13.75s
```

Список 23 тестів файлів ЛР6 (`pytest -v`) — у [evidence/pytest.txt](evidence/pytest.txt). Лінтер, типи й
`grep HTTPException` по `app/` (лише обробник у `main.py`) — [evidence/lint.txt](evidence/lint.txt).

Тести шляху помилки (18) і дефект, який ловить кожен:

| Тест | Дефект |
|---|---|
| `test_problem.py::test_problem_has_five_fields_and_extras_on_top` | власні поля вкладені чи загублені (без `extra="allow"` тест червоний: [evidence/problem_extra.txt](evidence/problem_extra.txt)) |
| `test_problem.py::test_problem_media_type_and_case_header` | `application/json` замість problem+json; відповідь без `X-Request-ID` |
| `test_errors.py::test_every_error_is_problem_json` (7 випадків) | маршрут чи фреймворк віддає свій формат (422, 404 шляху, 405, 401, 403, 404 об'єкта, 400) або не той `type` |
| `test_errors.py::test_validation_lists_bad_fields` | немає `errors` з `loc`; обробник без `jsonable_encoder` падає на `ValueError` у `ctx` (500 замість 422) |
| `test_errors.py::test_rule_409_carries_own_fields` | 409 без власних полів (`field`, `deck_id`); числа в `title` |
| `test_errors.py::test_crash_is_500_without_traceback` | трасування чи текст винятку в тілі; немає запису в журналі з тим самим id |
| `test_errors.py::test_db_down_is_503_with_retry_after` | недоступна база дає 500 замість 503; немає `Retry-After` |
| `test_errors.py::test_file_error_in_code_stays_500` | баг коду з `OSError` маскується під 503 (знахідка рев'ю) |
| `test_errors.py::test_request_id_kept_or_generated` | чужий id замінюється; небезпечний id з переводом рядка потрапляє в журнал |
| `test_openapi_compat.py::test_no_breaking_changes_against_snapshot` | несумісна зміна схеми проти еталона |
| `test_openapi_compat.py::test_checker_catches_each_sign_and_allows_optional_field` | перевірка не бачить зниклого поля, зміни типу чи нового обов'язкового поля або хибно лається на необов'язкове |
| `test_versions.py::test_after_sunset_v1_is_410_and_v2_works` | після дати v1 відповідає 404/200 замість 410 з `successor` і `docs` |

Тести на 500 і 503 ідуть через `ASGITransport(raise_app_exceptions=False)` — аналог
`raise_server_exceptions=False` з методички для клієнта httpx. Інакше тест падав би з вихідним винятком, і
здавалося б, що обробник не працює.

## 9. Висновок

До цієї роботи у сервісі було **чотири** формати помилки, а не три, як у методичці
([evidence/errors_before.txt](evidence/errors_before.txt)):

1. `{"detail": "рядок"}` — `HTTPException` у маршрутах і `Conflict` через власний обробник;
2. `{"detail": [...]}` — валідація FastAPI;
3. `text/plain` «Internal Server Error» — необроблений виняток;
4. `{"status": "degraded", "db": "down"}` з кодом 503 — `/healthz`.

Останнім я знайшла третій формат — `text/plain` 500. Він з'явився лише тоді, коли я зупинила контейнер бази й
надіслала запит входу. Жоден тест і жоден звичайний виклик API цей формат не показували: тести ходять у тестову
базу, яка завжди жива, а 500 з'являється тільки при справжньому збої інфраструктури. Виявила його перевірка
«зупинити залежність і подивитися відповідь». Вона ж показала четвертий формат: `/healthz` мав свій JSON.

Дві знахідки під час роботи:

- `alembic` у фікстурі тестів (`fileConfig`) вимикав уже створені логери застосунку, тож трасування 500 у
  тестах губилось. Виправлено `disable_existing_loggers=False`; помилку виявив тест
  `test_crash_is_500_without_traceback`, який перевіряє журнал через `caplog`.
- Тест входу ЛР5 порівнював тіла відмов до байта. Після появи `instance` тіла законно різняться id
  випадку, тож тест тепер порівнює всі поля, крім `instance` (див. розділ 6).

## Скріншоти

Swagger-знімки зроблено на окремому сервісі (порт 8006, тимчасова база PostgreSQL у docker); токен на знімках приховано.

![/docs загалом: v1 колод перекреслений (deprecated), окремі групи decks v1 (застаріла) і decks v2, схема Problem](screenshots/docs_overview.png)

*/docs загалом: v1 колод перекреслений (deprecated), окремі групи decks v1 (застаріла) і decks v2, схема Problem.*

![Крок 6: у `/docs` описано не лише 201, а й 401, 409, 410, 422 з `application/problem+json` і моделлю](screenshots/docs_post_decks_responses.png)

*Крок 6: у `/docs` описано не лише 201, а й 401, 409, 410, 422 з `application/problem+json` і моделлю.*

![422 problem+json з переліком хибних полів у `errors`, заголовки `X-Request-ID`](screenshots/swagger_422.png)

*422 problem+json з переліком хибних полів у `errors`, заголовки `X-Request-ID`.*

![409 `duplicate` з власним полем `field`](screenshots/swagger_409_duplicate.png)

*409 `duplicate` з власним полем `field`.*

![409 `deck-archived` з власним полем `deck_id`](screenshots/swagger_409_archived.png)

*409 `deck-archived` з власним полем `deck_id`.*

![404 `not-found` у єдиному форматі](screenshots/swagger_404.png)

*404 `not-found` у єдиному форматі.*

![503 `unavailable` з `Retry-After: 5` при зупиненій базі (контейнер зупинено на час знімка)](screenshots/swagger_503_healthz.png)

*503 `unavailable` з `Retry-After: 5` при зупиненій базі (контейнер зупинено на час знімка).*

![v1: відповідь 200 із заголовками `deprecation`, `sunset` (HTTP-дата), `link: successor-version`](screenshots/swagger_v1_headers.png)

*v1: відповідь 200 із заголовками `deprecation`, `sunset` (HTTP-дата), `link: successor-version`.*

![v2: створення колоди, нова схема з об'єктом `limits`](screenshots/swagger_v2_post.png)

*v2: створення колоди, нова схема з об'єктом `limits`.*

![v2: читання колоди (`limits`, `archived_at`)](screenshots/swagger_v2_get.png)

*v2: читання колоди (`limits`, `archived_at`).*

![після дати вимкнення (`V1_DECKS_SUNSET=2020-01-01`) v1 дає 410 із `successor` і `docs`](screenshots/swagger_v1_410.png)

*після дати вимкнення (`V1_DECKS_SUNSET=2020-01-01`) v1 дає 410 із `successor` і `docs`.*

![після дати v2 працює далі (200)](screenshots/swagger_v2_after_sunset.png)

*після дати v2 працює далі (200).*

![Крок 2, 8: `pytest -q` (110 passed) і список 23 тестів ЛР6](screenshots/pytest.png)

*Крок 2, 8: `pytest -q` (110 passed) і список 23 тестів ЛР6.*

![Крок 2: мутація без `extra="allow"` робить тест червоним](screenshots/problem_extra.png)

*Крок 2: мутація без `extra="allow"` робить тест червоним.*

![ruff, mypy і `grep HTTPException app/` (лише обробник у `main.py`)](screenshots/lint.png)

*ruff, mypy і `grep HTTPException app/` (лише обробник у `main.py`).*

![Крок 4-5: `X-Request-ID` (`probe-42`), `/boom` 500 без трасування в тілі, трасування в журналі з тим самим id](screenshots/crash.png)

*Крок 4-5: `X-Request-ID` (`probe-42`), `/boom` 500 без трасування в тілі, трасування в журналі з тим самим id.*

![Три відповіді повним текстом з заголовками (422, 409)](screenshots/examples_422_409.png)

*Три відповіді повним текстом з заголовками (422, 409).*

![503 з `Retry-After` при зупиненій базі, рядки журналу](screenshots/db_down.png)

*503 з `Retry-After` при зупиненій базі, рядки журналу.*

![Обхід хибними запитами до роботи (lab-05): різні формати](screenshots/errors_before.png)

*Обхід хибними запитами до роботи (lab-05): різні формати.*

![Той самий обхід після роботи: усе problem+json](screenshots/errors_after.png)

*Той самий обхід після роботи: усе problem+json.*

![Крок 6: перейменування поля валить тест і називає зникле поле](screenshots/compat_break.png)

*Крок 6: перейменування поля валить тест і називає зникле поле.*

![Крок 7: сумісна зміна, еталон змінено лише додаванням](screenshots/compat_change.png)

*Крок 7: сумісна зміна, еталон змінено лише додаванням.*

![Звірка контракту з OpenAPI: DIFF немає](screenshots/contract.png)

*Звірка контракту з OpenAPI: DIFF немає.*

![Крок 8: v2 і v1 з заголовками, вкладені картки без `Deprecation`, метрика `v1_decks_call` за клієнтами](screenshots/versions.png)

*Крок 8: v2 і v1 з заголовками, вкладені картки без `Deprecation`, метрика `v1_decks_call` за клієнтами.*

![410 з `successor` і `docs`, v2 працює](screenshots/versions_410.png)

*410 з `successor` і `docs`, v2 працює.*

