# Звіт до ЛР3. Проєктування ресурсів, методів і кодів стану

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 3. Проєктування ресурсів, методів і кодів стану
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
  Ресурси роботи: `decks` (довідник), `cards` (вкладені в колоду), `attempts` (подія — спроба відповіді).
- Гілка: `lab-03` (назва за правилом репозиторію: одна ЛР — гілка `lab-NN`).
  Запит на злиття: _створюється після публікації репозиторію на GitHub_.
- Коміт, у якому таблиця й реалізація узгоджені: `7aa928b` («коди відмов у responses, звірка таблиці з
  OpenAPI (16/16)»). Після рев'ю коміт `b546c68` змінив поведінку двох рядків (422 на `created_after` без
  часової зони, 409 на ключ ідемпотентності з іншим тілом); коди в таблиці ті самі, звірка знову 16/16.
- Запуск: `uv sync`, потім `uv run uvicorn app.main:app --port 8000`.
- Користувач до ЛР5 — заглушка: заголовок `X-User-Id` (1 — admin, 2 — ann, 3 — bob, засіяні при старті).

## 1. Інвентаризація до роботи

Маршрути до змін збережені в [docs/contract-before.txt](../../docs/contract-before.txt). Що в коді ЛР2
суперечило вимогам ЛР3: `GET /decks` повертав голий масив (`-> list[DeckPublic]`) з одним фільтром `q`
без сортування; `DELETE /decks/{id}` відповідав 404 на повтор і не перевіряв власника; канонічних адрес
спроб не було.

## 2. Таблиця «ресурс — метод — код стану» (кінцева редакція)

Повний контракт з іменниками й загальними правилами: [docs/api-contract.md](../../docs/api-contract.md).
Колонка «Ідемп.» для POST — «—»: метод не ідемпотентний; поведінку при повторі описано в обґрунтуванні.

| Шлях | Метод | Безп. | Ідемп. | Успіх | Відмови | Обґрунтування |
|------|-------|:-----:|:------:|:-----:|---------|---------------|
| /decks | GET | так | так | 200 | 401, 422 | Колекція власних колод: фільтри q, archived, created_after (лише з часовою зоною); sort з білого списку; 422 на limit поза 1..100 чи чужий sort. |
| /decks | POST | ні | — | 201 | 401, 409, 422 | Повтор створить другу колоду з тією ж назвою → 409 (назва унікальна в межах власника), отже повтор безпечний: другий рядок не з'явиться. |
| /decks/{deck_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса колоди; чужа або відсутня → 404. |
| /decks/{deck_id} | PATCH | ні | — | 200 | 400, 401, 404, 409, 422 | Часткова зміна, у т.ч. `archived`; 409 на дубль назви чи порушення `new_per_day ≤ daily_goal` разом зі збереженим значенням. |
| /decks/{deck_id} | DELETE | ні | так | 204 | 401, 422 | Повтор теж 204: кінцевий стан той самий — колоди немає. Чужа колода не видаляється й теж дає 204 (нічого не розкриває). |
| /decks/{deck_id}/cards | GET | так | так | 200 | 401, 404, 422 | Вкладений перелік: картка без колоди не існує; той самий набір, що `/cards?deck_id=`. |
| /decks/{deck_id}/cards | POST | ні | — | 201 | 401, 404, 409, 422 | Location на `/cards/{id}`. Повтор з тим самим front → 409 (front унікальний у колоді); в архівну колоду → 409. |
| /cards | GET | так | так | 200 | 401, 422 | Картки всіх власних колод, фільтр deck_id; конверт. |
| /cards/{card_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса картки без знання колоди. |
| /cards/{card_id} | PATCH | ні | — | 200 | 400, 401, 404, 409, 422 | Виправлення тексту картки; 409 на дубль front у колоді чи архівну колоду. |
| /cards/{card_id} | DELETE | ні | так | 204 | 401, 422 | Повтор → 204, як для колоди. Дозволено й в архівній колоді: це прибирання, а не навчання. |
| /attempts | POST | ні | — (з ключем: так) | 201 | 401, 404, 409, 422 | Заголовок `Idempotency-Key`: повтор з тим самим ключем повертає ту саму спробу (той самий id), другої не створює; той самий ключ з іншим тілом → 409. 404 — картка чужа/відсутня, 409 — колода архівна. |
| /attempts | GET | так | так | 200 | 401, 422 | Журнал власних спроб, фільтри card_id і correct; новіші спершу. |
| /attempts/{attempt_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса спроби. |
| /admin/decks/{deck_id} | DELETE | ні | так | 204 | 401, 403, 422 | Модерація: будь-яка колода; повтор → 204; роутер закритий роллю admin. |
| /admin/cards/{card_id} | DELETE | ні | так | 204 | 401, 403, 422 | Те саме для картки. |

Загальні правила, записані в контракті:

- Чужий ресурс → **404**, той самий, що для неіснуючого id (див. розділ 7).
- 422 — тіло, параметри запиту чи id у шляху не пройшли схему (`/decks/abc` теж 422, тому 422 є в кожному
  рядку з `{id}`). Порожнє тіло PATCH → 400.
- Колекції — конверт `items/total/limit/offset`; порожній результат — 200 з `"items": []`.
- Створення — 201, `Location` на канонічну адресу, повний об'єкт у тілі. Успіх без тіла — 204.

## 3. Звірка таблиці з реалізацією (крок 8)

Скрипт [scripts/contract_check.py](../../scripts/contract_check.py) читає таблицю з `docs/api-contract.md`,
бере коди з `app.openapi()` і порівнює для кожної пари «метод + шлях». Коди відмов оголошені в декораторах
через `responses=codes(...)` ([app/api/deps.py](../../app/api/deps.py)), тому OpenAPI відображає реальні відповіді.

Перший прогін ([contract_check_first.txt](evidence/contract_check_first.txt)) дав 7 розбіжностей: у
таблиці не було 422 для маршрутів з цілим `{id}` у шляху. Виправлено таблицю, бо 422 тут правильний
(FastAPI валідує шлях). Поточний вивід ([contract_check.txt](evidence/contract_check.txt)):

```text
$ uv run python -m scripts.contract_check
ok   DELETE /api/v1/admin/cards/{card_id}      spec=['204', '401', '403', '422'] table=['204', '401', '403', '422']
ok   DELETE /api/v1/admin/decks/{deck_id}      spec=['204', '401', '403', '422'] table=['204', '401', '403', '422']
ok   GET    /api/v1/attempts                   spec=['200', '401', '422'] table=['200', '401', '422']
ok   POST   /api/v1/attempts                   spec=['201', '401', '404', '409', '422'] table=['201', '401', '404', '409', '422']
ok   GET    /api/v1/attempts/{attempt_id}      spec=['200', '401', '404', '422'] table=['200', '401', '404', '422']
ok   GET    /api/v1/cards                      spec=['200', '401', '422'] table=['200', '401', '422']
ok   DELETE /api/v1/cards/{card_id}            spec=['204', '401', '422'] table=['204', '401', '422']
ok   GET    /api/v1/cards/{card_id}            spec=['200', '401', '404', '422'] table=['200', '401', '404', '422']
ok   PATCH  /api/v1/cards/{card_id}            spec=['200', '400', '401', '404', '409', '422'] table=['200', '400', '401', '404', '409', '422']
ok   GET    /api/v1/decks                      spec=['200', '401', '422'] table=['200', '401', '422']
ok   POST   /api/v1/decks                      spec=['201', '401', '409', '422'] table=['201', '401', '409', '422']
ok   DELETE /api/v1/decks/{deck_id}            spec=['204', '401', '422'] table=['204', '401', '422']
ok   GET    /api/v1/decks/{deck_id}            spec=['200', '401', '404', '422'] table=['200', '401', '404', '422']
ok   PATCH  /api/v1/decks/{deck_id}            spec=['200', '400', '401', '404', '409', '422'] table=['200', '400', '401', '404', '409', '422']
ok   GET    /api/v1/decks/{deck_id}/cards      spec=['200', '401', '404', '422'] table=['200', '401', '404', '422']
ok   POST   /api/v1/decks/{deck_id}/cards      spec=['201', '401', '404', '409', '422'] table=['201', '401', '404', '409', '422']
```

**Розбіжностей між таблицею та OpenAPI немає: 16 з 16 рядків `ok`.** Свідомо залишених розбіжностей немає.

## 4. Протокол перевірок curl

Сирий протокол: [evidence/curl.txt](evidence/curl.txt) (сервер `uv run uvicorn app.main:app --port 8000`,
сховище в пам'яті засіяне при старті; тіла JSON відформатовані, заголовки — як віддав сервер).
Що перевірено, по порядку:

| Запит | Очікування | Результат |
|---|---|---|
| POST /decks | 201 + Location | 201, `location: /api/v1/decks/1` |
| POST /decks/1/cards | 201 + Location на канонічну адресу | 201, `location: /api/v1/cards/1` |
| POST /decks/1/cards, той самий front | 409 | 409 |
| POST /attempts, `Idempotency-Key: a-1`, двічі | одна спроба | обидва 201, обидва `"id": 1` |
| POST /attempts, `a-1`, інше тіло | 409 | 409 |
| PATCH /decks/1 `{"archived": true}` | 200 | 200, `"archived": true` |
| POST /attempts в архівній колоді | 409 | 409 |
| GET /decks?limit=0 | 422 | 422 |
| GET /decks?sort=id; drop table | 422 | 422 |
| GET /decks?created_after без зони | 422 | 422 (`timezone_aware`) |
| GET /decks?created_after=…+02:00&archived=true | 200, конверт | 200, `total: 1` |
| GET /decks?archived=false | 200, порожній конверт | 200, `items: []` |
| GET /decks/1 від bob | 404 | 404 |
| DELETE /cards/1, двічі | 204 без тіла, обидва | 204 / 204, без `content-length` і тіла |

```text
$ curl -i -X POST localhost:8000/api/v1/decks -H X-User-Id: 2 -H Content-Type: application/json -d {"title":"Іспанська A1","daily_goal":30,"new_per_day":5}
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 14:28:48 GMT
server: uvicorn
content-length: 162
content-type: application/json
location: /api/v1/decks/1
x-process-time: 15.0

{
    "title": "Іспанська A1",
    "description": "",
    "daily_goal": 30,
    "new_per_day": 5,
    "id": 1,
    "owner_id": 2,
    "archived": false,
    "created_at": "2026-12-16T14:28:49.049859Z"
}

$ curl -i -X POST localhost:8000/api/v1/decks/1/cards -H X-User-Id: 2 -H Content-Type: application/json -d {"front":"correr","back":"бігти"}
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 14:28:49 GMT
server: uvicorn
content-length: 57
content-type: application/json
location: /api/v1/cards/1
x-process-time: 19.7

{
    "id": 1,
    "deck_id": 1,
    "front": "correr",
    "back": "бігти"
}

$ curl -i -X POST localhost:8000/api/v1/decks/1/cards -H X-User-Id: 2 -H Content-Type: application/json -d {"front":"correr","back":"інше"}
HTTP/1.1 409 Conflict
date: Wed, 16 Dec 2026 14:28:50 GMT
server: uvicorn
content-length: 82
content-type: application/json
x-process-time: 1.6

{
    "detail": "у колоді вже є картка з таким питанням"
}

$ curl -i -X POST localhost:8000/api/v1/attempts -H X-User-Id: 2 -H Idempotency-Key: a-1 -H Content-Type: application/json -d {"card_id":1,"correct":true,"response_ms":2300}
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 14:28:50 GMT
server: uvicorn
content-length: 110
content-type: application/json
location: /api/v1/attempts/1
x-process-time: 14.3

{
    "id": 1,
    "card_id": 1,
    "user_id": 2,
    "correct": true,
    "response_ms": 2300,
    "answered_at": "2026-12-16T14:28:51.338828Z"
}

$ curl -i -X POST localhost:8000/api/v1/attempts -H X-User-Id: 2 -H Idempotency-Key: a-1 -H Content-Type: application/json -d {"card_id":1,"correct":true,"response_ms":2300}
HTTP/1.1 201 Created
date: Wed, 16 Dec 2026 14:28:51 GMT
server: uvicorn
content-length: 110
content-type: application/json
location: /api/v1/attempts/1
x-process-time: 2.3

{
    "id": 1,
    "card_id": 1,
    "user_id": 2,
    "correct": true,
    "response_ms": 2300,
    "answered_at": "2026-12-16T14:28:51.338828Z"
}

$ curl -i -X POST localhost:8000/api/v1/attempts -H X-User-Id: 2 -H Idempotency-Key: a-1 -H Content-Type: application/json -d {"card_id":1,"correct":false,"response_ms":900}
HTTP/1.1 409 Conflict
date: Wed, 16 Dec 2026 14:28:52 GMT
server: uvicorn
content-length: 91
content-type: application/json
x-process-time: 2.7

{
    "detail": "Idempotency-Key уже використано для іншого запиту"
}

$ curl -i -X PATCH localhost:8000/api/v1/decks/1 -H X-User-Id: 2 -H Content-Type: application/json -d {"archived":true}
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:28:53 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 2.6

{
    "title": "Іспанська A1",
    "description": "",
    "daily_goal": 30,
    "new_per_day": 5,
    "id": 1,
    "owner_id": 2,
    "archived": true,
    "created_at": "2026-12-16T14:28:49.049859Z"
}

$ curl -i -X POST localhost:8000/api/v1/attempts -H X-User-Id: 2 -H Content-Type: application/json -d {"card_id":1,"correct":false,"response_ms":800}
HTTP/1.1 409 Conflict
date: Wed, 16 Dec 2026 14:28:53 GMT
server: uvicorn
content-length: 103
content-type: application/json
x-process-time: 1.6

{
    "detail": "колода в архіві: картки й відповіді не змінюються"
}

$ curl -i -X GET localhost:8000/api/v1/decks?limit=0 -H X-User-Id: 2
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 14:28:54 GMT
server: uvicorn
content-length: 144
content-type: application/json
x-process-time: 4.6

{
    "detail": [
        {
            "type": "greater_than_equal",
            "loc": [
                "query",
                "limit"
            ],
            "msg": "Input should be greater than or equal to 1",
            "input": "0",
            "ctx": {
                "ge": 1
            }
        }
    ]
}

$ curl -i -X GET localhost:8000/api/v1/decks?sort=id%3B+drop+table -H X-User-Id: 2
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 14:28:54 GMT
server: uvicorn
content-length: 228
content-type: application/json
x-process-time: 1.5

{
    "detail": [
        {
            "type": "literal_error",
            "loc": [
                "query",
                "sort"
            ],
            "msg": "Input should be 'title', '-title', 'created_at' or '-created_at'",
            "input": "id; drop table",
            "ctx": {
                "expected": "'title', '-title', 'created_at' or '-created_at'"
            }
        }
    ]
}

$ curl -i -X GET localhost:8000/api/v1/decks?created_after=2026-01-01T00:00:00 -H X-User-Id: 2
HTTP/1.1 422 Unprocessable Content
date: Wed, 16 Dec 2026 14:28:55 GMT
server: uvicorn
content-length: 140
content-type: application/json
x-process-time: 1.6

{
    "detail": [
        {
            "type": "timezone_aware",
            "loc": [
                "query",
                "created_after"
            ],
            "msg": "Input should have timezone info",
            "input": "2026-01-01T00:00:00"
        }
    ]
}

$ curl -i -X GET localhost:8000/api/v1/decks?created_after=2026-01-01T00:00:00%2B02:00&archived=true -H X-User-Id: 2
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:28:56 GMT
server: uvicorn
content-length: 205
content-type: application/json
x-process-time: 2.1

{
    "items": [
        {
            "title": "Іспанська A1",
            "description": "",
            "daily_goal": 30,
            "new_per_day": 5,
            "id": 1,
            "owner_id": 2,
            "archived": true,
            "created_at": "2026-12-16T14:28:49.049859Z"
        }
    ],
    "total": 1,
    "limit": 20,
    "offset": 0
}

$ curl -i -X GET localhost:8000/api/v1/decks?archived=false -H X-User-Id: 2
HTTP/1.1 200 OK
date: Wed, 16 Dec 2026 14:28:58 GMT
server: uvicorn
content-length: 44
content-type: application/json
x-process-time: 1.2

{
    "items": [],
    "total": 0,
    "limit": 20,
    "offset": 0
}

$ curl -i -X GET localhost:8000/api/v1/decks/1 -H X-User-Id: 3
HTTP/1.1 404 Not Found
date: Wed, 16 Dec 2026 14:28:58 GMT
server: uvicorn
content-length: 47
content-type: application/json
x-process-time: 2.0

{
    "detail": "колоду не знайдено"
}

$ curl -i -X DELETE localhost:8000/api/v1/cards/1 -H X-User-Id: 2
HTTP/1.1 204 No Content
date: Wed, 16 Dec 2026 14:28:59 GMT
server: uvicorn
content-type: application/json
x-process-time: 1.7

$ curl -i -X DELETE localhost:8000/api/v1/cards/1 -H X-User-Id: 2
HTTP/1.1 204 No Content
date: Wed, 16 Dec 2026 14:28:59 GMT
server: uvicorn
content-type: application/json
x-process-time: 1.1
```

## 5. Тести

Межі параметрів колекції перевірені з обох боків: `limit` 0 і 101 → 422, 1 і 100 → 200; `offset` −1 і
10 001 → 422, 10 000 → 200.

Ідемпотентність — [tests/test_idempotency.py](../../tests/test_idempotency.py); межі й форма колекції —
[tests/test_collection.py](../../tests/test_collection.py); 409, вкладений перелік і чужі об'єкти —
[tests/test_rules.py](../../tests/test_rules.py). Повний вивід: [evidence/pytest.txt](evidence/pytest.txt).

```text
$ uv run pytest -v
...
tests/test_collection.py::test_bad_query_is_422[limit-0] PASSED          [  6%]
tests/test_collection.py::test_bad_query_is_422[limit-101] PASSED        [  8%]
tests/test_collection.py::test_bad_query_is_422[limit-ceiling] PASSED    [ 11%]
tests/test_collection.py::test_bad_query_is_422[negative-offset] PASSED  [ 13%]
tests/test_collection.py::test_bad_query_is_422[offset-10001] PASSED     [ 15%]
tests/test_collection.py::test_bad_query_is_422[sort-injection] PASSED   [ 17%]
tests/test_collection.py::test_bad_query_is_422[unknown-param] PASSED    [ 20%]
tests/test_collection.py::test_bad_query_is_422[naive-datetime] PASSED   [ 22%]
tests/test_collection.py::test_edge_query_is_200[params0] PASSED         [ 24%]
tests/test_collection.py::test_edge_query_is_200[params1] PASSED         [ 26%]
tests/test_collection.py::test_envelope_and_empty_result PASSED          [ 28%]
tests/test_collection.py::test_sort_and_stable_pages PASSED              [ 31%]
tests/test_collection.py::test_filters_archived_false_and_created_after PASSED [ 33%]
tests/test_collection.py::test_collection_shows_only_own PASSED          [ 35%]
tests/test_idempotency.py::test_delete_is_idempotent PASSED              [ 71%]
tests/test_idempotency.py::test_repeat_post_keeps_one_row PASSED         [ 73%]
tests/test_idempotency.py::test_post_without_key_creates_two PASSED      [ 75%]
tests/test_idempotency.py::test_same_key_other_body_is_409 PASSED        [ 77%]
tests/test_rules.py::test_duplicate_front_in_deck_is_409 PASSED          [ 86%]
tests/test_rules.py::test_archived_deck_rejects_changes_with_409 PASSED  [ 88%]
tests/test_rules.py::test_nested_list_equals_filter PASSED               [ 91%]
tests/test_rules.py::test_foreign_objects_are_404 PASSED                 [ 93%]
======================== 45 passed, 1 warning in 1.92s ========================
```

Попередження в підсумку — `StarletteDeprecationWarning` від `fastapi.testclient` у тестах ЛР1
(`tests/test_system.py`), до коду ЛР3 не стосується.

## 6. Обґрунтування двох рішень

### 6.1 Пагінація: зсув (`limit`/`offset`)

Очікуваний розмір колекцій (оцінка за предметною областю, не вимір): колод у користувача — десятки;
карток у колоді — сотні, рідко кілька тисяч; спроб — росте щодня, тисячі за місяць активного навчання.

Для колод і карток вибрано зсув: клієнту потрібні «сторінка N» і `total` для лічильника, а при сотнях рядків
ціна OFFSET (СУБД однаково проходить пропущені рядки, документація PostgreSQL «LIMIT and OFFSET») мізерна.
Межі в схемі: `limit` 1..100 (за замовчуванням 20), `offset` 0..10 000 — стеля не дає попросити сторінку,
яку база шукатиме довго. Порядок стабільний: після колонки з `sort` у хвості завжди `id`
(тест `test_sort_and_stable_pages`: дві сторінки без перетину).

Для журналу спроб це рішення тимчасове: коли історія одного користувача перейде за 10 000 рядків, потрібен
курсор за `(answered_at, id)`. Тоді змінюються лише параметри колекції спроб, конверт той самий.

### 6.2 Ідемпотентність POST /attempts: заголовок `Idempotency-Key`

Мобільний клієнт відправив відповідь, з'єднання обірвалось — клієнт не знає, чи записалась спроба, і
повторює. Без захисту в журналі дві спроби, статистика навчання спотворена.

Вибрано заголовок `Idempotency-Key`: клієнт генерує ключ на одну відповідь; сервер зберігає ключ разом зі
спробою (ключ унікальний у межах користувача) і на повтор повертає ту саму спробу з тим самим `id`, 201 і
`Location`. Той самий ключ з іншим тілом — 409: це помилка клієнта, а не повтор.

Другий спосіб — `PUT /attempts/{uuid}` з ідентифікатором від клієнта — не підійшов з двох причин:

1. PUT означає «покласти/замінити стан за цією адресою». Спроба — незмінна подія журналу: повтор з іншим
   тілом мав би її перезаписати, а переписувати історію відповідей не можна.
2. Ідентифікатори всіх ресурсів сервісу видає сервер (цілі числа); клієнтський UUID як первинний ключ
   лише для спроб зробив би їх винятком у всіх маршрутах і схемах.

Обмеження реалізації (позначене в коді як `shortcut`): ключі зберігаються безстроково в пам'яті процесу;
у ЛР4 — унікальний індекс `(user_id, idempotency_key)` у PostgreSQL.

## 7. Правило для чужого ресурсу: 404

Записане в контракті: чужий ресурс → 404, той самий, що для неіснуючого id, щоб перебір id не підказував,
які номери зайняті. Реалізація: умова власника стоїть у запиті до сховища (`get(id, owner_id)`), тож чужий
рядок для обробника просто не існує, і `or_404` перетворює `None` на 404.

Обробники, де правило застосоване:

| Обробник | Файл | Що шукається з умовою власника |
|---|---|---|
| `get_deck` — GET /decks/{id} | app/api/decks.py | колода |
| `patch_deck` — PATCH /decks/{id} | app/api/decks.py | колода |
| `create_card` — POST /decks/{id}/cards | app/api/cards.py | колода |
| `list_deck_cards` — GET /decks/{id}/cards | app/api/cards.py | колода |
| `get_card` — GET /cards/{id} | app/api/cards.py | картка (через власника колоди) |
| `patch_card` — PATCH /cards/{id} | app/api/cards.py | картка, потім її колода |
| `create_attempt` — POST /attempts | app/api/attempts.py | картка, потім її колода |
| `get_attempt` — GET /attempts/{id} | app/api/attempts.py | спроба |

Колекції (`list_decks`, `list_cards`, `list_attempts`) фільтрують за власником і чужого не показують
(тест `test_collection_shows_only_own`). DELETE `/decks/{id}` і `/cards/{id}` на чужий об'єкт нічого не
видаляє й відповідає 204, як на повтор: кінцевий стан «у мене цього немає» досягнуто, існування чужого
не розкрито (тест у `tests/test_rules.py`). Адмінські DELETE під `/admin` діють на будь-який об'єкт, роутер
закритий роллю (403 для не-адміна).

## 8. Висновки

- Маршрути — іменники; дії над станом (архівування) — поле, яке змінює PATCH.
- Кожна пара «метод + шлях» має оголошені коди, і таблиця з ними збігається (скрипт, 16/16).
- Повтори безпечні: DELETE — 204 щоразу; POST колод і карток — 409 на природний ключ; POST спроб —
  `Idempotency-Key`.
- Передбачені ситуації не дають 500: під час рев'ю знайдено й виправлено 500 на `created_after` без
  часової зони (тепер 422, тест `naive-datetime`).
