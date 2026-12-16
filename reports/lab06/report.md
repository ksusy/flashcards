# Звіт до ЛР6. Помилки problem+json і версіонування API

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 6. Єдиний формат помилок і зміна контракту без поломки клієнтів
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
- Гілка: `lab-06` (у методичці — `lab-06-errors`). Запит на злиття: _після публікації репозиторію_.
- Запуск: `uv sync`, `make run` (тепер з `--log-config logging.json`: `rid` у кожному рядку журналу).

## 1. Коміти

| Коміт | Що |
|---|---|
| `b9b02c2` | чекліст, каталог `docs/errors.md`, `errors_base_uri`, обхід хибними запитами **до** змін |
| `68edd7d` | `Problem` і `problem()`, тест без застосунку |
| `f49f8d9` | ієрархія `AppError` за каталогом; обмеження бази → вид помилки; жодного `HTTPException` у маршрутах |
| `84ae4bf` | X-Request-ID: проміжний обробник, `instance`, `rid` у кожному записі журналу |
| `2510e8d` | тест однакової відмови входу порівнює тіло без `instance` (див. розділ 9) |
| `717bc09` | чотири обробники, 503 з `Retry-After`, тести шляху помилки |
| `d5c67b3` | помилки в специфікації як problem+json, еталон `docs/openapi.json`, тест несумісності |
| `c83ab61` | сумісна зміна у v1 (`archived_at`), тест старого клієнта |
| `4ca9328` | v2 колод, v1 `deprecated`, `Deprecation`/`Sunset`/`Link`, 410 після дати |
| `43ead91` | рев'ю: 503 лише на збої з'єднання з базою |

## 2. Каталог видів помилок

[docs/errors.md](../../docs/errors.md). Ієрархія [app/core/errors.py](../../app/core/errors.py) повторює його
рядок у рядок: клас знає лише хвіст `type`, повну адресу складає обробник із `errors_base_uri`.
Винятки лежать в `app/core`, а не в `app/errors.py`, бо їх кидають сервіси й репозиторії, а тим заборонено
імпортувати FastAPI (тест `tests/test_layers.py`). Модель `Problem`, функція `problem()` і `app_error()` —
у [app/errors.py](../../app/errors.py), поруч з API.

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

Усі хвости стабільні й без змінних частин; у кожного — своя гілка клієнтського коду. Інші коди фреймворку
(наприклад, 413) ідуть з `type: about:blank`.

## 3. Три відповіді повним текстом

**422** — схема (перелік хибних полів у `errors`), **409** — бізнес-правило (власні поля), **503** — недоступна
база (`Retry-After`). Кожну відповідь знято одним запитом до живого сервера
([examples_422_409.txt](evidence/examples_422_409.txt), [db_down.txt](evidence/db_down.txt)):

```text
$ curl -si -X POST localhost:8000/api/v1/decks -H 'Authorization: Bearer $T' -H 'Content-Type: application/json' -d '{"title":"","daily_goal":0}'
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 15:48:47 GMT
server: uvicorn
x-request-id: f23cd3767659
content-length: 492
content-type: application/problem+json
x-process-time: 14.1

{
    "type": "https://flashcards.example/problems/validation",
    "title": "Запит не пройшов перевірку",
    "status": 422,
    "detail": "хибних полів: 2",
    "instance": "urn:flashcards:case:f23cd3767659",
    "errors": [
        {
            "type": "string_too_short",
            "loc": [
                "body",
                "title"
            ],
            "msg": "String should have at least 1 character",
            "input": "",
            "ctx": {
                "min_length": 1
            }
        },
        {
            "type": "greater_than_equal",
            "loc": [
                "body",
                "daily_goal"
            ],
            "msg": "Input should be greater than or equal to 1",
            "input": 0,
            "ctx": {
                "ge": 1
            }
        }
    ]
}

$ curl -si -X POST localhost:8000/api/v1/decks/253/cards -H 'Authorization: Bearer $T' -H 'Content-Type: application/json' -d '{"front":"q","back":"a"}'   # колода 253 в архіві
HTTP/1.1 409 Conflict
date: Wed, 16 Dec 2026 15:48:48 GMT
server: uvicorn
x-request-id: 245d40f561cd
content-length: 278
content-type: application/problem+json
x-process-time: 17.6

{
    "type": "https://flashcards.example/problems/deck-archived",
    "title": "Колода в архіві",
    "status": 409,
    "detail": "колода 253 в архіві: картки й відповіді не змінюються",
    "instance": "urn:flashcards:case:245d40f561cd",
    "deck_id": 253
}

$ curl -si -X POST localhost:8000/api/v1/decks -H 'Authorization: Bearer $T' -H 'Content-Type: application/json' -d '{"title":"архів 2"}'   # дубль назви без огляду на регістр
HTTP/1.1 409 Conflict
date: Wed, 16 Dec 2026 15:48:49 GMT
server: uvicorn
x-request-id: f900d22da325
content-length: 243
content-type: application/problem+json
x-process-time: 16.0

{
    "type": "https://flashcards.example/problems/duplicate",
    "title": "Такий об'єкт уже існує",
    "status": 409,
    "detail": "колода з такою назвою вже є",
    "instance": "urn:flashcards:case:f900d22da325",
    "field": "title"
}
```

```text
$ docker compose stop db
$ curl -si -H 'X-Request-ID: db-down-1' -d 'username=petro@example.com&password=secret-123' localhost:8000/api/v1/auth/token
HTTP/1.1 503 Service Unavailable
date: Wed, 16 Dec 2026 15:48:09 GMT
server: uvicorn
retry-after: 5
x-request-id: db-down-1
content-length: 266
content-type: application/problem+json

{"type":"https://flashcards.example/problems/unavailable","title":"Сервіс тимчасово недоступний","status":503,"detail":"база даних недоступна, повторіть пізніше","instance":"urn:flashcards:case:db-down-1"}
(time_total 0.265981s)

$ curl -si localhost:8000/healthz
HTTP/1.1 503 Service Unavailable
date: Wed, 16 Dec 2026 15:48:10 GMT
server: uvicorn
retry-after: 5
x-request-id: 60e20347b894
content-length: 247
content-type: application/problem+json
x-process-time: 14.3

{"type":"https://flashcards.example/problems/unavailable","title":"Сервіс тимчасово недоступний","status":503,"detail":"немає з'єднання з базою даних","instance":"urn:flashcards:case:60e20347b894"}

$ grep db-down-1 журнал-сервера
2026-12-16 16:48:10,813 WARNING:  rid=db-down-1 база недоступна rid=db-down-1: ConnectionError('unexpected connection_lost() call')
2026-12-16 16:48:10,814 INFO:     rid=db-down-1 127.0.0.1:61129 - "POST /api/v1/auth/token HTTP/1.1" 503 Service Unavailable
2026-12-16 16:48:10,814 ERROR:    rid=db-down-1 Exception in ASGI application
```

До цієї роботи той самий вхід при зупиненій базі відповідав `500 text/plain` «Internal Server Error»
через 4.5 с. Тепер — 503 problem+json за 0.27 с: `connect_args={"timeout": 3}` і перелік `DB_DOWN`.

## 4. Обробники й ідентифікатор випадку

[app/main.py](../../app/main.py), рівно чотири:

| Обробник | Що ловить |
|---|---|
| `on_app_error` → `AppError` | усі види каталогу, кинуті маршрутами, сервісами й репозиторіями (400, 401, 403, 404, 409, 410, 503 `/healthz`) |
| `on_invalid` → `RequestValidationError` | хибне тіло, параметри чи шлях → 422 `validation` з `errors` (через `jsonable_encoder`; пароль у `input` маскується) |
| `on_http` → `StarletteHTTPException` | те, що кидає сам фреймворк: невідомий шлях (404), метод (405, з `Allow`), відсутній токен від `OAuth2PasswordBearer` (401, з `WWW-Authenticate`); інші коди — `about:blank` |
| `on_crash` → `Exception` | `DB_DOWN` → 503 `unavailable` з `Retry-After` і попередженням у журналі; решта → журнал з повним трасуванням і `rid`, тіло 500 `internal` без подробиць |

Порушені обмеження бази (`IntegrityError`) окремого обробника не мають: `flush()` у
[app/repositories/common.py](../../app/repositories/common.py) перекладає ім'я обмеження у вид каталогу
(`duplicate`, `goal-exceeded`). Невідоме обмеження лишається винятком і стає 500.

Проміжний обробник `request_id` зберігає присланий `X-Request-ID`, якщо він безпечного вигляду
(`[A-Za-z0-9._-]{1,64}` — без переводу рядка в журнал), інакше генерує 12 hex-знаків. Він кладе id у
`request.state` і контекстну змінну та повертає заголовок. `problem()` теж ставить заголовок: відповідь
обробника `Exception` не проходить через проміжні обробники. Фільтр `RequestIdFilter`
([app/core/logs.py](../../app/core/logs.py), [logging.json](../../logging.json)) додає `rid=` у кожен
запис — і застосунку, і журналу доступу uvicorn.

Рядок журналу з id випадку поруч із тим самим значенням в `instance` ([crash.txt](evidence/crash.txt),
тимчасовий маршрут `/boom` з [scripts/boom_app.py](../../scripts/boom_app.py)):

```text
$ T=<access-токен petro>; for u in /api/v1/decks/abc /api/v1/nowhere /boom; do curl -s -o /dev/null -w "%{http_code} %{content_type}" -H "Authorization: Bearer $T" localhost:8000$u; done
/api/v1/decks/abc 422 application/problem+json
/api/v1/nowhere 404 application/problem+json
/boom 500 application/problem+json

$ curl -si -H 'X-Request-ID: boom-7' localhost:8000/boom
HTTP/1.1 500 Internal Server Error
date: Wed, 16 Dec 2026 15:48:01 GMT
server: uvicorn
x-request-id: boom-7
content-length: 233
content-type: application/problem+json

{"type":"https://flashcards.example/problems/internal","title":"Внутрішня помилка","status":500,"detail":"Випадок boom-7: повідомте його підтримці","instance":"urn:flashcards:case:boom-7"}

$ grep -n -A12 "rid=boom-7 необроблений" журнал-сервера   # трасування в журналі з тим самим id
358:2026-12-16 16:48:01,553 ERROR:    rid=boom-7 необроблений виняток rid=boom-7
359-  + Exception Group Traceback (most recent call last):
360-  |   File "C:\Users\kseni\Desktop\flashcards\.venv\Lib\site-packages\starlette\_utils.py", line 104, in create_collapsing_task_group
361-  |     async with anyio.create_task_group() as tg:
362-  |                ~~~~~~~~~~~~~~~~~~~~~~~^^
363-  |   File "C:\Users\kseni\Desktop\flashcards\.venv\Lib\site-packages\anyio\_backends\_asyncio.py", line 871, in __aexit__
364-  |     raise BaseExceptionGroup(
365-  |         "unhandled errors in a TaskGroup", self._exceptions
366-  |     ) from None
367-  | ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception)
368-  +-+---------------- 1 ----------------
369-    | Traceback (most recent call last):
370-    |   File "C:\Users\kseni\Desktop\flashcards\.venv\Lib\site-packages\starlette\middleware\errors.py", line 164, in __call__
```

`Traceback` є в журналі (рядок 358 і далі, `rid=boom-7`), а в тілі його немає. `instance` —
`urn:flashcards:case:boom-7`, той самий рядок у заголовку `x-request-id`.

Обхід хибними запитами до й після ([errors_before.txt](evidence/errors_before.txt),
[errors_after.txt](evidence/errors_after.txt)):

```text
# ПІСЛЯ: той самий обхід хибними запитами
GET /api/v1/decks/abc (схема) -> 422 application/problem+json
    {"type":"https://flashcards.example/problems/validation","title":"Запит не пройшов перевірку","status":422,"detail":"хибних полів: 1","insta
GET /api/v1/nowhere (шлях) -> 404 application/problem+json
    {"type":"https://flashcards.example/problems/not-found","title":"Ресурс не знайдено","status":404,"detail":"Not Found","instance":"urn:flash
DELETE /health (метод) -> 405 application/problem+json
    {"type":"https://flashcards.example/problems/method-not-allowed","title":"Метод не підтримується","status":405,"detail":"Method Not Allowed"
GET /api/v1/decks без токена -> 401 application/problem+json
    {"type":"https://flashcards.example/problems/unauthorized","title":"Потрібна автентифікація","status":401,"detail":"Not authenticated","inst
DELETE /api/v1/admin/decks/1 (роль) -> 403 application/problem+json
    {"type":"https://flashcards.example/problems/forbidden","title":"Недостатньо прав","status":403,"detail":"дія потребує ролі admin","instance
GET /api/v1/decks/999999 (немає) -> 404 application/problem+json
    {"type":"https://flashcards.example/problems/not-found","title":"Ресурс не знайдено","status":404,"detail":"колоду не знайдено","instance":"
POST /api/v1/decks дубль (правило) -> 409 application/problem+json
    {"type":"https://flashcards.example/problems/duplicate","title":"Такий об'єкт уже існує","status":409,"detail":"колода з такою назвою вже є"
PATCH /api/v1/decks/{id} {} (порожнє) -> 400 application/problem+json
    {"type":"https://flashcards.example/problems/empty-update","title":"Порожня зміна","status":400,"detail":"PATCH без жодного поля нічого не з
POST /api/v1/decks тіло-рядок -> 422 application/problem+json
    {"type":"https://flashcards.example/problems/validation","title":"Запит не пройшов перевірку","status":422,"detail":"хибних полів: 1","insta
```

## 5. Еталон специфікації й тест несумісності

Коди помилок описані в `responses` кожного маршруту як `application/problem+json` зі схемою `Problem`.
Для 422 фреймворк підставляв власну схему `HTTPValidationError` (формат `{"detail": [...]}`), якого сервіс
більше не віддає. `main.openapi()` замінює її на `Problem`. Звірка таблиці контракту з OpenAPI: 21/21.

Еталон — `docs/openapi.json` (той самий файл, що з ЛР2 лежить у репозиторії; окремий
`tests/openapi_snapshot.json` дублював би його). Тест
[tests/test_openapi_compat.py](../../tests/test_openapi_compat.py) шукає три ознаки несумісності:

- зниклий маршрут або поле в будь-якій схемі;
- змінений тип поля;
- нове обов'язкове поле у схемі **тіла запиту**.

Нове обов'язкове поле у схемі відповіді — не поломка: старий клієнт його не читає, а FastAPI позначає
поля з усталеним значенням у вихідній схемі як required. Навмисна поломка — `card_slots` перейменовано на
`slots_left` ([compat_break.txt](evidence/compat_break.txt)):

```text
# навмисна поломка: у DeckPublic поле card_slots перейменовано на slots_left
$ uv run pytest -q -vv tests/test_openapi_compat.py
========================= 1 failed, 1 passed in 0.94s =========================
E         +     'DeckListItem.card_slots: поле зникло',
E         +     'DeckPublic.card_slots: поле зникло',
E         Left contains 2 more items, first extra item: 'DeckListItem.card_slots: поле зникло'
E       AssertionError: assert ['DeckListIte... поле зникло'] == []

# назву повернуто
$ uv run pytest -q tests/test_openapi_compat.py
2 passed in 0.56s
```

## 6. Сумісна зміна у v1

У відповідь колоди (`DeckPublic`, отже й елемент списку) додано необов'язкове поле
`archived_at: datetime | None = None` — дату архівації. Еталон після зміни: лише додані рядки
([compat_change.txt](evidence/compat_change.txt)):

```text
$ git diff --stat docs/openapi.json   # еталон після сумісної зміни
 docs/openapi.json | 24 ++++++++++++++++++++++++
 1 file changed, 24 insertions(+)
$ git diff docs/openapi.json | grep -c "^-[^-]"   # видалених рядків
0
$ uv run pytest -q tests/test_compat_v1.py tests/test_openapi_compat.py
4 passed in 0.85s
```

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

Старий тест ЛР2 `test_create_returns_201_location_and_public_fields` перевіряв **точний** набір полів
(`set(body) == PUBLIC`), тобто поводився як клієнт з `extra="forbid"`. Таку помилку методичка й описує:
він забороняв будь-яке нове поле. У коміті `c83ab61` перевірку змінено на «усі обіцяні поля є»
(`PUBLIC <= set(body)`).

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
`test_v2_shape_and_shared_service` створює колоду через v2 і читає через v1).

Роутер v1 колод — `deprecated=True` (у `/docs` перекреслений). Залежність `sunset` на рівні роутера ставить
`Deprecation: true`, `Sunset: Wed, 30 Jun 2027 23:59:59 GMT` (HTTP-дата) і
`Link: </api/v2/...>; rel="successor-version"`. Після дати `settings.v1_decks_sunset` (`V1_DECKS_SUNSET`)
відповідає 410 `gone` з полями `successor` (новий шлях) і `docs` (документація переходу)
([versions.txt](evidence/versions.txt), [versions_410.txt](evidence/versions_410.txt) — знято після додавання `docs`):

```text
$ curl -si -X POST localhost:8000/api/v2/decks -H 'Authorization: Bearer $T' -H 'Content-Type: application/json' -d '{"title":"Версії","limits":{"daily_goal":30,"new_per_day":5}}'
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 15:55:50 GMT
server: uvicorn
content-length: 200
content-type: application/json
location: /api/v2/decks/255
x-process-time: 84.7
x-request-id: b84d873e75cd

{
    "id": 255,
    "owner_id": 11,
    "title": "Версії",
    "description": "",
    "limits": {
        "daily_goal": 30,
        "new_per_day": 5
    },
    "settings": {},
    "archived_at": null,
    "card_slots": 500,
    "created_at": "2026-12-16T15:55:51.516711Z"
}

$ curl -si localhost:8000/api/v1/decks/255 -H 'Authorization: Bearer $T'   # та сама колода через v1
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 15:55:51 GMT
server: uvicorn
content-length: 206
content-type: application/json
deprecation: true
sunset: Wed, 30 Jun 2027 23:59:59 GMT
link: </api/v2/decks/255>; rel="successor-version"
x-process-time: 22.6
x-request-id: 00faff0f0509

{
    "title": "Версії",
    "description": "",
    "daily_goal": 30,
    "new_per_day": 5,
    "settings": {},
    "id": 255,
    "owner_id": 11,
    "archived": false,
    "card_slots": 500,
    "created_at": "2026-12-16T15:55:51.516711Z",
    "archived_at": null
}

$ grep v1_decks_call журнал-сервера   # метрика звернень до v1
2026-12-16 16:55:52,566 INFO:     rid=00faff0f0509 v1_decks_call user=11 agent=curl/8.12.1 /api/v1/decks/255

# сервер запущено з V1_DECKS_SUNSET=2020-01-01T00:00:00Z (дата вимкнення в минулому)
$ curl -si localhost:8000/api/v1/decks/1114 -H "Authorization: Bearer $T"
HTTP/1.1 410 Gone
date: Wed, 16 Dec 2026 20:56:25 GMT
server: uvicorn
x-request-id: e498aa273bc4
content-length: 283
content-type: application/problem+json
x-process-time: 15.7

{
    "type": "https://flashcards.example/problems/gone",
    "title": "Версію API вимкнено",
    "status": 410,
    "detail": "/api/v1/decks вимкнено 2020-01-01; перейдіть на v2",
    "instance": "urn:flashcards:case:e498aa273bc4",
    "successor": "/api/v2/decks/1114",
    "docs": "/docs"
}

$ curl -s -o /dev/null -w '%{http_code}' localhost:8000/api/v2/decks/1114 -H "Authorization: Bearer $T"
200
```

**План виведення v1 колод:**

1. **Дата вимкнення — 30.06.2027 23:59:59 UTC**, у трьох місцях: заголовок `Sunset`, `V1_DECKS_SUNSET` у
   налаштуваннях, розділ «Версія 2 колод» у [docs/api-contract.md](../../docs/api-contract.md).
2. **Метрика звернень `v1_decks_call`**: рядок журналу на кожне звернення до v1 з `user` (id з токена),
   `agent` (User-Agent: версія мобільного застосунку) і шляхом. Розбиття за клієнтами — групування за
   `user` і `agent`. У ЛР10 той самий лічильник стане метрикою `api_v1_decks_requests_total{agent}`.
3. **Строк на переїзд — пів року** (до 30.06.2027). Щомісяця вибірка `v1_decks_call` за `agent`; клієнтам,
   які ще ходять у v1, — лист із посиланням на `Link: successor-version`.
4. **v1 уже зведено до перетворювача**: схеми v1 і v2, спільний `DeckService`. Виправлення правила
   робиться один раз і діє в обох версіях.
5. **Після дати** — 410 problem+json з `successor` і `docs` на всі `/api/v1/decks*`, не 404 і не мовчазне
   видалення. Через ще один реліз прибираються схеми v1 і роутер `app/api/decks.py`.

## 8. Тести

```text
$ uv run pytest -q
.....................................                                    [100%]
109 passed in 14.62s

$ uv run pytest -v tests/test_problem.py tests/test_errors.py tests/test_openapi_compat.py tests/test_compat_v1.py tests/test_versions.py
tests/test_problem.py::test_problem_has_five_fields_and_extras_on_top PASSED [  4%]
tests/test_problem.py::test_problem_media_type_and_case_header PASSED    [  8%]
tests/test_errors.py::test_request_id_kept_or_generated PASSED           [ 13%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks/abc-headers0-None-422-validation] PASSED [ 17%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/nowhere-headers1-None-404-not-found] PASSED [ 21%]
tests/test_errors.py::test_every_error_is_problem_json[DELETE-/health-headers2-None-405-method-not-allowed] PASSED [ 26%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks-headers3-None-401-unauthorized] PASSED [ 30%]
tests/test_errors.py::test_every_error_is_problem_json[DELETE-/api/v1/admin/decks/1-headers4-None-403-forbidden] PASSED [ 34%]
tests/test_errors.py::test_every_error_is_problem_json[GET-/api/v1/decks/999999-headers5-None-404-not-found] PASSED [ 39%]
tests/test_errors.py::test_every_error_is_problem_json[PATCH-/api/v1/decks/1-headers6-body6-400-empty-update] PASSED [ 43%]
tests/test_errors.py::test_validation_lists_bad_fields PASSED            [ 47%]
tests/test_errors.py::test_rule_409_carries_own_fields PASSED            [ 52%]
tests/test_errors.py::test_crash_is_500_without_traceback PASSED         [ 56%]
tests/test_errors.py::test_db_down_is_503_with_retry_after PASSED        [ 60%]
tests/test_errors.py::test_file_error_in_code_stays_500 PASSED           [ 65%]
tests/test_openapi_compat.py::test_no_breaking_changes_against_snapshot PASSED [ 69%]
tests/test_openapi_compat.py::test_checker_catches_each_sign_and_allows_optional_field PASSED [ 73%]
tests/test_compat_v1.py::test_old_client_still_reads_v1_deck PASSED      [ 78%]
tests/test_compat_v1.py::test_new_field_is_visible_to_new_clients PASSED [ 82%]
tests/test_versions.py::test_v1_announces_sunset PASSED                  [ 86%]
tests/test_versions.py::test_v2_shape_and_shared_service PASSED          [ 91%]
tests/test_versions.py::test_after_sunset_v1_is_410_and_v2_works PASSED  [ 95%]
tests/test_versions.py::test_v1_decks_marked_deprecated_in_openapi PASSED [100%]
============================= 23 passed in 2.50s ==============================
```

Тести шляху помилки й дефект, який ловить кожен:

| Тест | Дефект |
|---|---|
| `test_problem.py::test_problem_has_five_fields_and_extras_on_top` | власні поля вкладені чи загублені (без `extra="allow"` тест червоний, перевірено) |
| `test_problem.py::test_problem_media_type_and_case_header` | `application/json` замість problem+json; відповідь без `X-Request-ID` |
| `test_errors.py::test_every_error_is_problem_json[×7]` | маршрут чи фреймворк віддає свій формат (422, 404 шляху, 405, 401, 403, 404 об'єкта, 400) або не той `type` |
| `test_errors.py::test_validation_lists_bad_fields` | немає `errors` з `loc`; обробник без `jsonable_encoder` падає на `ValueError` у `ctx` (500 замість 422) |
| `test_errors.py::test_rule_409_carries_own_fields` | 409 без власних полів (`field`, `deck_id`); числа в `title` |
| `test_errors.py::test_crash_is_500_without_traceback` | трасування чи текст винятку в тілі; немає запису в журналі з тим самим id |
| `test_errors.py::test_db_down_is_503_with_retry_after` | недоступна база дає 500 замість 503; немає `Retry-After` |
| `test_errors.py::test_file_error_in_code_stays_500` | баг коду з `OSError` маскується під 503 (знахідка рев'ю) |
| `test_errors.py::test_request_id_kept_or_generated` | чужий id замінюється; небезпечний id з переводом рядка потрапляє в журнал |
| `test_openapi_compat.py::test_no_breaking_changes_against_snapshot` | несумісна зміна схеми проти еталона |
| `test_openapi_compat.py::test_checker_catches_each_sign_and_allows_optional_field` | перевірка не бачить зниклого поля, зміни типу чи нового обов'язкового поля або хибно лається на необов'язкове |
| `test_versions.py::test_after_sunset_v1_is_410_and_v2_works` | після дати v1 відповідає 404/200 замість 410 з `successor` |

Усі `unsafe`-тести (500, 503) ідуть через `ASGITransport(raise_app_exceptions=False)`. Інакше тест падав
би з вихідним винятком, і здавалося б, що обробник не працює.

## 9. Висновок

До цієї роботи у сервісі було **чотири** формати помилки, а не три, як у методичці
([errors_before.txt](evidence/errors_before.txt)):

1. `{"detail": "рядок"}` — `HTTPException` у маршрутах і `Conflict` через власний обробник;
2. `{"detail": [...]}` — валідація FastAPI;
3. `text/plain` «Internal Server Error» — необроблений виняток;
4. `{"status": "degraded", "db": "down"}` з кодом 503 — `/healthz`.

Останній — `text/plain` 500 — знайшовся лише тоді, коли я зупинив контейнер бази й надіслав запит входу.
Жоден тест і жоден звичайний виклик API цей формат не показували. Тести ходять у тестову базу, яка завжди
жива, а 500 з'являється тільки при справжньому збої інфраструктури. Знайшла його перевірка «зупинити
залежність і подивитися відповідь». Вона ж показала, що відповідь чекала 4.5 с: без тайм-ауту з'єднання
клієнт не отримав би й 503 вчасно.

Дві знахідки під час роботи:

- `alembic` у фікстурі тестів (`fileConfig`) вимикав уже створені логери застосунку, тож трасування 500 у
  тестах губилось. Виправлено `disable_existing_loggers=False`; знайшов тест
  `test_crash_is_500_without_traceback`, який перевіряє журнал через `caplog`.
- Тест входу ЛР5 порівнював тіла відмов до байта. Після появи `instance` тіла законно різняться id
  випадку, тож тест тепер порівнює всі поля, крім `instance`.
