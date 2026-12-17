# Звіт до ЛР3. Проєктування ресурсів, методів і кодів стану власного API

- Дисципліна: ОК 24. Технології серверного програмування та API
- Робота: лабораторна робота 3. Проєктування ресурсів, методів і кодів стану власного API
- Предметна область: сервіс карток для вивчення — User, Deck, Card, StudyAttempt.
  Ресурси роботи: `decks` (довідниковий об'єкт), `cards` (картки колоди), `attempts` (подія — спроба відповіді).
- Репозиторій: https://github.com/ksusy/flashcards. Гілка: [lab-03](https://github.com/ksusy/flashcards/tree/lab-03) (назва за правилом репозиторію: одна ЛР — гілка
  `lab-NN`; у методичці — `lab-03-api-design`). Зміни роботи: [lab-02...lab-03](https://github.com/ksusy/flashcards/compare/lab-02...lab-03).
- Коміт, у якому таблиця й реалізація узгоджені: [`dfa816e`](https://github.com/ksusy/flashcards/commit/dfa816e) — остання зміна
  `docs/api-contract.md`; звірку 16/16 у [evidence/contract_check.txt](evidence/contract_check.txt) знято на ньому.
- Запуск: `uv sync`, потім `uv run uvicorn app.main:app --port 8000`. Перевірено з чистого клону
  ([evidence/clean_clone.txt](evidence/clean_clone.txt)): без `.env`, `/health` → 200, `POST /api/v1/decks` → 201.
- Користувач до ЛР5 — заглушка: заголовок `X-User-Id` (1 — admin, 2 — ann, 3 — bob, засіяні при старті).

## 1. Інвентаризація до роботи

Маршрути до змін збережені в [docs/contract-before.txt](../../docs/contract-before.txt). Що в коді ЛР2
суперечило вимогам ЛР3: `GET /decks` повертав голий масив (`-> list[DeckPublic]`) з одним фільтром `q`
без сортування; `DELETE /decks/{id}` відповідав 404 на повтор і не перевіряв власника; канонічних адрес
спроб не було.

Відображення індивідуального завдання. Довідниковий об'єкт — колода (`decks`), подія — спроба (`attempts`:
хто, коли, яку картку, з яким результатом). Суб'єкт — користувач: окремого ресурсу `/users` у ЛР3 немає,
бо реєстрація й вхід — тема ЛР5, а до того користувача задає заглушка `X-User-Id`. Третім ресурсом з
канонічними маршрутами взято картку (`cards`): вона має власні поля й життєвий цикл (створення, зміна,
видалення), тож це ресурс, а не поле колоди.

## 2. Таблиця «ресурс — метод — код стану» (кінцева редакція)

Повний контракт з іменниками й загальними правилами: [docs/api-contract.md](../../docs/api-contract.md).
Колонка «Ідемп.» для POST — «—», як вимагає методичка: метод не ідемпотентний, а поведінку при повторі
описано в обґрунтуванні. PATCH не ідемпотентний — «ні».

| Шлях | Метод | Безп. | Ідемп. | Успіх | Відмови | Обґрунтування |
|------|-------|:-----:|:------:|:-----:|---------|---------------|
| /decks | GET | так | так | 200 | 401, 422 | Колекція власних колод: фільтри q, archived, created_after (лише з часовою зоною); sort з білого списку; 422 на limit поза 1..100 чи чужий sort. |
| /decks | POST | ні | — | 201 | 401, 409, 422 | Повтор другої колоди не створить: назва унікальна в межах власника → 409. |
| /decks/{deck_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса колоди; чужа або відсутня → 404. |
| /decks/{deck_id} | PATCH | ні | ні | 200 | 400, 401, 404, 409, 422 | Часткова зміна, у т.ч. `archived`; 409 — дубль назви або нове значення разом зі збереженим порушує `new_per_day ≤ daily_goal` (обидва поля в тілі — 422 від схеми). |
| /decks/{deck_id} | DELETE | ні | так | 204 | 401, 422 | Повтор теж 204: кінцевий стан той самий — колоди немає. Чужа колода не видаляється й теж дає 204 (нічого не розкриває). |
| /decks/{deck_id}/cards | GET | так | так | 200 | 401, 404, 422 | Вкладений перелік: картка без колоди не існує; той самий набір, що `/cards?deck_id=`. |
| /decks/{deck_id}/cards | POST | ні | — | 201 | 401, 404, 409, 422 | Location на `/cards/{id}`. Повтор з тим самим front → 409 (front унікальний у колоді); в архівну колоду → 409. |
| /cards | GET | так | так | 200 | 401, 422 | Картки всіх власних колод, фільтр deck_id; конверт. |
| /cards/{card_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса картки без знання колоди. |
| /cards/{card_id} | PATCH | ні | ні | 200 | 400, 401, 404, 409, 422 | Виправлення тексту картки; 409 на дубль front у колоді чи архівну колоду. |
| /cards/{card_id} | DELETE | ні | так | 204 | 401, 422 | Повтор → 204, як для колоди. Дозволено й в архівній колоді: це прибирання, а не навчання. |
| /attempts | POST | ні | — | 201 | 401, 404, 409, 422 | Повтор без ключа створює нову спробу. З заголовком `Idempotency-Key` повтор з тим самим ключем повертає ту саму спробу (той самий id), другої не створює; той самий ключ з іншим тілом → 409. 404 — картка чужа/відсутня, 409 — колода архівна. |
| /attempts | GET | так | так | 200 | 401, 422 | Журнал власних спроб, фільтри card_id і correct; новіші спершу. |
| /attempts/{attempt_id} | GET | так | так | 200 | 401, 404, 422 | Канонічна адреса спроби. |
| /admin/decks/{deck_id} | DELETE | ні | так | 204 | 401, 403, 422 | Модерація: будь-яка колода; повтор → 204; роутер закритий роллю admin. |
| /admin/cards/{card_id} | DELETE | ні | так | 204 | 401, 403, 422 | Те саме для картки. |

Загальні правила, записані в контракті:

- Чужий ресурс → **404**, той самий, що для неіснуючого id (див. розділ 7).
- 422 — тіло, параметри запиту чи id у шляху не пройшли схему (`/decks/abc` теж 422, тому 422 є в кожному
  рядку з `{id}`). PATCH з порожнім об'єктом `{}` → 400; відсутнє чи нерозбірне тіло → 422.
- Тіло відмови — формат FastAPI: `{"detail": "текст"}` для 400, 401, 403, 404, 409 і список полів з `loc`
  для 422. Єдиний формат `application/problem+json` (RFC 9457) запроваджено пізніше, у ЛР8.
- Колекції — конверт `items/total/limit/offset`; порожній результат — 200 з `"items": []`.
- Створення — 201, `Location` на канонічну адресу, повний об'єкт у тілі. Успіх без тіла — 204 без тіла й
  без `Content-Type` (DELETE оголошені з `response_class=Response`).

## 3. Звірка таблиці з реалізацією (крок 8)

Скрипт [scripts/contract_check.py](../../scripts/contract_check.py) читає таблицю з `docs/api-contract.md`,
бере коди з `app.openapi()` і порівнює для кожної пари «метод + шлях». Коди відмов оголошені в декораторах
через `responses=codes(...)` ([app/api/deps.py](../../app/api/deps.py)), тому OpenAPI відображає реальні відповіді.
Службові маршрути ЛР1 (`/health`, `/sync`, `/async`, `/hash`, `/hash-thread`) лежать поза префіксом `/api/v1`
і поза контрактом, тому скрипт їх не звіряє.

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

Сервер `uv run uvicorn app.main:app --port 8000`, сховище в пам'яті засіяне при старті. Команди нижче —
дослівно ті, що виконано (можна вставити в bash); відповіді — сирі, як їх віддав сервер. Те саме у файлі
[evidence/curl.txt](evidence/curl.txt).

| Запит | Очікування | Результат |
|---|---|---|
| POST /decks | 201 + Location | 201, `location: /api/v1/decks/1` |
| POST /decks з тією ж назвою в іншому регістрі | 409 | 409 |
| POST /decks/1/cards | 201 + Location на канонічну адресу | 201, `location: /api/v1/cards/1` |
| POST /decks/1/cards, той самий front | 409 | 409 |
| POST /attempts, `Idempotency-Key: a-1`, двічі | одна спроба | обидва 201, обидва `"id":1` |
| POST /attempts, `a-1`, інше тіло | 409 | 409 |
| PATCH /decks/1 `{"archived": true}` | 200 | 200, `"archived":true` |
| POST /attempts в архівній колоді | 409 | 409 |
| GET /decks?limit=0 і ?limit=1000000 | 422 | 422, 422 |
| GET /decks?sort=id; drop table | 422 | 422 |
| GET /decks?expand=secret_field | 422 | 422 (`extra_forbidden`) |
| GET /decks?created_after без зони | 422 | 422 (`timezone_aware`) |
| GET /decks?created_after=…+02:00&archived=true | 200, конверт | 200, `"total":1` |
| GET /decks?archived=false | 200, порожній конверт | 200, `"items":[]` |
| GET /decks/999999 | 404 | 404 |
| GET /decks/1 від bob | 404, як для відсутньої | 404, те саме тіло |
| DELETE /cards/1, двічі | 204 без тіла, обидва | 204 / 204, без тіла, `Content-Length` і `Content-Type` |

```text
$ curl -i -X POST localhost:8000/api/v1/decks -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"title":"Іспанська A1","daily_goal":30,"new_per_day":5}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:38:48 GMT
server: uvicorn
content-length: 162
content-type: application/json
location: /api/v1/decks/1
x-process-time: 16.9

{"title":"Іспанська A1","description":"","daily_goal":30,"new_per_day":5,"id":1,"owner_id":2,"archived":false,"created_at":"2026-12-17T00:38:49.399884Z"}

$ curl -i -X POST localhost:8000/api/v1/decks -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"title":"іспанська  a1"}'
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 00:38:49 GMT
server: uvicorn
content-length: 62
content-type: application/json
x-process-time: 2.6

{"detail":"колода з такою назвою вже є"}

$ curl -i -X POST localhost:8000/api/v1/decks/1/cards -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"front":"correr","back":"бігти"}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:38:49 GMT
server: uvicorn
content-length: 57
content-type: application/json
location: /api/v1/cards/1
x-process-time: 24.3

{"id":1,"deck_id":1,"front":"correr","back":"бігти"}

$ curl -i -X POST localhost:8000/api/v1/decks/1/cards -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"front":"correr","back":"інше"}'
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 00:38:49 GMT
server: uvicorn
content-length: 82
content-type: application/json
x-process-time: 1.6

{"detail":"у колоді вже є картка з таким питанням"}

$ curl -i -X POST localhost:8000/api/v1/attempts -H 'X-User-Id: 2' -H 'Idempotency-Key: a-1' -H 'Content-Type: application/json' -d '{"card_id":1,"correct":true,"response_ms":2300}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:38:50 GMT
server: uvicorn
content-length: 110
content-type: application/json
location: /api/v1/attempts/1
x-process-time: 11.1

{"id":1,"card_id":1,"user_id":2,"correct":true,"response_ms":2300,"answered_at":"2026-12-17T00:38:50.622859Z"}

$ curl -i -X POST localhost:8000/api/v1/attempts -H 'X-User-Id: 2' -H 'Idempotency-Key: a-1' -H 'Content-Type: application/json' -d '{"card_id":1,"correct":true,"response_ms":2300}'
HTTP/1.1 201 Created
date: Thu, 17 Dec 2026 00:38:50 GMT
server: uvicorn
content-length: 110
content-type: application/json
location: /api/v1/attempts/1
x-process-time: 1.6

{"id":1,"card_id":1,"user_id":2,"correct":true,"response_ms":2300,"answered_at":"2026-12-17T00:38:50.622859Z"}

$ curl -i -X POST localhost:8000/api/v1/attempts -H 'X-User-Id: 2' -H 'Idempotency-Key: a-1' -H 'Content-Type: application/json' -d '{"card_id":1,"correct":false,"response_ms":900}'
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 00:38:50 GMT
server: uvicorn
content-length: 91
content-type: application/json
x-process-time: 1.6

{"detail":"Idempotency-Key уже використано для іншого запиту"}

$ curl -i -X PATCH localhost:8000/api/v1/decks/1 -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"archived":true}'
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:38:50 GMT
server: uvicorn
content-length: 161
content-type: application/json
x-process-time: 1.9

{"title":"Іспанська A1","description":"","daily_goal":30,"new_per_day":5,"id":1,"owner_id":2,"archived":true,"created_at":"2026-12-17T00:38:49.399884Z"}

$ curl -i -X POST localhost:8000/api/v1/attempts -H 'X-User-Id: 2' -H 'Content-Type: application/json' -d '{"card_id":1,"correct":false,"response_ms":800}'
HTTP/1.1 409 Conflict
date: Thu, 17 Dec 2026 00:38:51 GMT
server: uvicorn
content-length: 103
content-type: application/json
x-process-time: 1.7

{"detail":"колода в архіві: картки й відповіді не змінюються"}

$ curl -i 'localhost:8000/api/v1/decks?limit=0' -H 'X-User-Id: 2'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:38:51 GMT
server: uvicorn
content-length: 144
content-type: application/json
x-process-time: 4.5

{"detail":[{"type":"greater_than_equal","loc":["query","limit"],"msg":"Input should be greater than or equal to 1","input":"0","ctx":{"ge":1}}]}

$ curl -i 'localhost:8000/api/v1/decks?limit=1000000' -H 'X-User-Id: 2'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:38:51 GMT
server: uvicorn
content-length: 148
content-type: application/json
x-process-time: 1.4

{"detail":[{"type":"less_than_equal","loc":["query","limit"],"msg":"Input should be less than or equal to 100","input":"1000000","ctx":{"le":100}}]}

$ curl -i 'localhost:8000/api/v1/decks?sort=id%3B+drop+table' -H 'X-User-Id: 2'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:38:51 GMT
server: uvicorn
content-length: 228
content-type: application/json
x-process-time: 1.7

{"detail":[{"type":"literal_error","loc":["query","sort"],"msg":"Input should be 'title', '-title', 'created_at' or '-created_at'","input":"id; drop table","ctx":{"expected":"'title', '-title', 'created_at' or '-created_at'"}}]}

$ curl -i 'localhost:8000/api/v1/decks?expand=secret_field' -H 'X-User-Id: 2'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:38:52 GMT
server: uvicorn
content-length: 126
content-type: application/json
x-process-time: 1.3

{"detail":[{"type":"extra_forbidden","loc":["query","expand"],"msg":"Extra inputs are not permitted","input":"secret_field"}]}

$ curl -i 'localhost:8000/api/v1/decks?created_after=2026-01-01T00:00:00' -H 'X-User-Id: 2'
HTTP/1.1 422 Unprocessable Content
date: Thu, 17 Dec 2026 00:38:52 GMT
server: uvicorn
content-length: 140
content-type: application/json
x-process-time: 1.3

{"detail":[{"type":"timezone_aware","loc":["query","created_after"],"msg":"Input should have timezone info","input":"2026-01-01T00:00:00"}]}

$ curl -i 'localhost:8000/api/v1/decks?created_after=2026-01-01T00:00:00%2B02:00&archived=true' -H 'X-User-Id: 2'
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:38:52 GMT
server: uvicorn
content-length: 205
content-type: application/json
x-process-time: 1.4

{"items":[{"title":"Іспанська A1","description":"","daily_goal":30,"new_per_day":5,"id":1,"owner_id":2,"archived":true,"created_at":"2026-12-17T00:38:49.399884Z"}],"total":1,"limit":20,"offset":0}

$ curl -i 'localhost:8000/api/v1/decks?archived=false' -H 'X-User-Id: 2'
HTTP/1.1 200 OK
date: Thu, 17 Dec 2026 00:38:52 GMT
server: uvicorn
content-length: 44
content-type: application/json
x-process-time: 1.3

{"items":[],"total":0,"limit":20,"offset":0}

$ curl -i localhost:8000/api/v1/decks/999999 -H 'X-User-Id: 2'
HTTP/1.1 404 Not Found
date: Thu, 17 Dec 2026 00:38:53 GMT
server: uvicorn
content-length: 47
content-type: application/json
x-process-time: 1.5

{"detail":"колоду не знайдено"}

$ curl -i localhost:8000/api/v1/decks/1 -H 'X-User-Id: 3'
HTTP/1.1 404 Not Found
date: Thu, 17 Dec 2026 00:38:53 GMT
server: uvicorn
content-length: 47
content-type: application/json
x-process-time: 1.3

{"detail":"колоду не знайдено"}

$ curl -i -X DELETE localhost:8000/api/v1/cards/1 -H 'X-User-Id: 2'
HTTP/1.1 204 No Content
date: Thu, 17 Dec 2026 00:38:53 GMT
server: uvicorn
x-process-time: 1.4



$ curl -i -X DELETE localhost:8000/api/v1/cards/1 -H 'X-User-Id: 2'
HTTP/1.1 204 No Content
date: Thu, 17 Dec 2026 00:38:54 GMT
server: uvicorn
x-process-time: 0.9
```

Жодного 500 і жодного трейсбека ([evidence/no_500.txt](evidence/no_500.txt)): `grep -rn
"status_code=500\|HTTPException(500" app/` нічого не знаходить, а в журналі uvicorn під час протоколу вище
`grep -c Traceback` дає 0.

## 5. Тести

Межі параметрів колекції перевірені з обох боків: `limit` 0, 101 і 1 000 000 → 422, `limit=1` → 200,
`limit=100` разом з `offset=10 000` → 200; `offset` −1 і 10 001 → 422. Невідомий параметр
(`?expand=secret`) → 422 завдяки `extra="forbid"` (тест `unknown-param`).

Ідемпотентність — [tests/test_idempotency.py](../../tests/test_idempotency.py); межі й форма колекції —
[tests/test_collection.py](../../tests/test_collection.py); 409, вкладений перелік і чужі об'єкти —
[tests/test_rules.py](../../tests/test_rules.py). Нижче — рядки цих файлів і двох тестів колод (409 на дубль
назви, 204 без тіла); повний вивід: [evidence/pytest.txt](evidence/pytest.txt). ruff і mypy чисті:
[evidence/lint.txt](evidence/lint.txt).

```text
$ uv run pytest -v
...
tests/test_collection.py::test_bad_query_is_422[limit-0] PASSED          [  8%]
tests/test_collection.py::test_bad_query_is_422[limit-101] PASSED        [ 10%]
tests/test_collection.py::test_bad_query_is_422[limit-ceiling] PASSED    [ 12%]
tests/test_collection.py::test_bad_query_is_422[negative-offset] PASSED  [ 14%]
tests/test_collection.py::test_bad_query_is_422[offset-10001] PASSED     [ 16%]
tests/test_collection.py::test_bad_query_is_422[sort-injection] PASSED   [ 18%]
tests/test_collection.py::test_bad_query_is_422[unknown-param] PASSED    [ 20%]
tests/test_collection.py::test_bad_query_is_422[naive-datetime] PASSED   [ 22%]
tests/test_collection.py::test_edge_query_is_200[params0] PASSED         [ 25%]
tests/test_collection.py::test_edge_query_is_200[params1] PASSED         [ 27%]
tests/test_collection.py::test_envelope_and_empty_result PASSED          [ 29%]
tests/test_collection.py::test_pages_do_not_overlap PASSED               [ 31%]
tests/test_collection.py::test_sort_and_stable_pages PASSED              [ 33%]
tests/test_collection.py::test_filters_archived_false_and_created_after PASSED [ 35%]
tests/test_collection.py::test_collection_shows_only_own PASSED          [ 37%]
tests/test_decks.py::test_duplicate_title_is_409 PASSED                  [ 50%]
tests/test_decks.py::test_delete_is_204_without_body PASSED              [ 62%]
tests/test_idempotency.py::test_delete_is_idempotent PASSED              [ 72%]
tests/test_idempotency.py::test_repeat_post_keeps_one_row PASSED         [ 75%]
tests/test_idempotency.py::test_post_without_key_creates_two PASSED      [ 77%]
tests/test_idempotency.py::test_same_key_other_body_is_409 PASSED        [ 79%]
tests/test_rules.py::test_duplicate_front_in_deck_is_409 PASSED          [ 87%]
tests/test_rules.py::test_archived_deck_rejects_changes_with_409 PASSED  [ 89%]
tests/test_rules.py::test_nested_list_equals_filter PASSED               [ 91%]
tests/test_rules.py::test_foreign_objects_are_404 PASSED                 [ 93%]
tests/test_cards.py::test_deck_delete_removes_its_cards PASSED           [  4%]
tests/test_decks.py::test_patch_empty_object_is_400 PASSED               [ 58%]
...
======================== 48 passed, 1 warning in 1.97s ========================
```

Попередження в підсумку — `StarletteDeprecationWarning` з імпорту `fastapi.testclient` (його використовують
тести ЛР1 у `tests/test_system.py`), до коду ЛР3 не стосується.

## 6. Обґрунтування двох рішень

### 6.1 Пагінація: зсув (`limit`/`offset`)

Очікуваний розмір колекцій (оцінка за предметною областю, не вимір): колод у користувача — десятки;
карток у колоді — сотні, рідко кілька тисяч; спроб — росте щодня, тисячі за місяць активного навчання.

Для колод і карток вибрано зсув: клієнту потрібні «сторінка N» і `total` для лічильника, а при сотнях рядків
ціна OFFSET (СУБД однаково проходить пропущені рядки, документація PostgreSQL «LIMIT and OFFSET») мізерна.
Межі в схемі: `limit` 1..100 (за замовчуванням 20), `offset` 0..10 000 — стеля не дає попросити сторінку,
яку база шукатиме довго. Порядок стабільний: після колонки з `sort` у хвості завжди `id`. Тести:
`test_sort_and_stable_pages` — два однакові запити з `offset=1` дають той самий набір;
`test_pages_do_not_overlap` — три сторінки по 2 з п'яти колод містять кожну колоду рівно один раз.
Тесту з рівними значеннями ключа сортування немає: назва колоди унікальна в межах власника, а `created_at`
ставить сервер, тож рівність напевно не відтворити. `id` у хвості — гарантія для таких випадків (у
PostgreSQL з ЛР4 `now()` однаковий для всієї транзакції), її видно в коді `DeckRepo.page`.

Обмеження для журналу спроб: зі стелею `offset ≤ 10 000` спроби, старші за 10 100-ту, сторінками не
дістати. Для навчального обсягу це прийнятно; коли історія користувача перейде за 10 000 рядків, потрібен
курсор за `(answered_at, id)`. Тоді змінюються лише параметри колекції спроб, конверт той самий.

### 6.2 Ідемпотентність POST /attempts: заголовок `Idempotency-Key`

Мобільний клієнт відправив відповідь, з'єднання обірвалось — клієнт не знає, чи записалась спроба, і
повторює. Без захисту в журналі дві спроби, статистика навчання спотворена.

Вибрано заголовок `Idempotency-Key`: клієнт генерує ключ на одну відповідь; сервер зберігає ключ разом зі
спробою (ключ шукається в межах користувача) і на повтор повертає ту саму спробу з тим самим `id`, 201 і
`Location`. Той самий ключ з іншим тілом — 409: це помилка клієнта, а не повтор.

Другий спосіб — `PUT /attempts/{uuid}` з ідентифікатором від клієнта — не підійшов з двох причин:

1. PUT означає «покласти/замінити стан за цією адресою». Спроба — незмінна подія журналу: повтор з іншим
   тілом мав би її перезаписати, а переписувати історію відповідей не можна.
2. Ідентифікатори всіх ресурсів сервісу видає сервер (цілі числа); клієнтський UUID як первинний ключ
   лише для спроб зробив би їх винятком у всіх маршрутах і схемах.

Обмеження реалізації (позначене в коді як `shortcut`): ключі зберігаються безстроково в пам'яті процесу;
у ЛР4 — унікальний індекс `(user_id, idempotency_key)` у PostgreSQL. Так само унікальність назви колоди й
front картки в ЛР3 перевіряє сервіс перед вставкою, а не індекс бази з перехопленням `IntegrityError`
(крок 6 методички): сховище в пам'яті одного процесу, і між перевіркою та вставкою немає `await`, тож
перегонів усередині процесу немає. Індекси й `IntegrityError` → 409 зроблено в ЛР4.

## 7. Правило для чужого ресурсу: 404

Записане в контракті: чужий ресурс → 404, той самий, що для неіснуючого id, щоб перебір id не підказував,
які номери зайняті. Реалізація: умова власника стоїть у запиті до сховища (`get(id, owner_id)`), тож чужий
рядок для обробника просто не існує, і `or_404` перетворює `None` на 404.

Обробники, де правило застосоване (усі перевіряє тест `test_foreign_objects_are_404`):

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
не розкрито (той самий тест: після чужого DELETE власниця далі бачить і колоду, і картку). Адмінські DELETE
під `/admin` діють на будь-який об'єкт, роутер закритий роллю (403 для не-адміна).

## 8. Висновки

- Маршрути — іменники; дії над станом (архівування) — поле, яке змінює PATCH.
- Кожна пара «метод + шлях» має оголошені коди, і таблиця з ними збігається (скрипт, 16/16).
- Повтори безпечні: DELETE — 204 щоразу; POST колод і карток — 409 на природний ключ; POST спроб —
  `Idempotency-Key`.
- Передбачені ситуації не дають 500: під час рев'ю знайдено й виправлено 500 на `created_after` без
  часової зони (тепер 422, тест `naive-datetime`); `grep` і журнал сервера 500 не показують.
