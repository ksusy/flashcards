# ЛР6. Помилки problem+json і версіонування — чекліст

## Питання вхідного контролю
1. `application/problem+json`: тип вмісту каже клієнту й проксі, що тіло — опис помилки за RFC 9457, а не дані;
   з `application/json` клієнт не відрізнить помилку від корисного тіла без читання коду стану.
2. `type`, `title`, `status`, `detail`, `instance`; код клієнта дивиться лише на `type`.
3. `title` — про вид помилки, однаковий для всіх випадків (групується, перекладається); числа випадку — у `detail`
   і власних полях.
4. Схема — 422, бізнес-правило — 409, недоступна база — 503 з `Retry-After`.
5. `AppError` (свої), `RequestValidationError`, `StarletteHTTPException`, `Exception`; без останнього —
   `text/plain` «Internal Server Error» поза форматом.
6. Сумісні: нове необов'язкове поле у відповіді, новий параметр з усталеним значенням; несумісні: прибрати
   чи перейменувати поле, змінити тип. Критерій: старий клієнт без правки працює.
7. `Deprecation` — ресурс застарів; `Sunset` — дата вимкнення (HTTP-дата); після неї — 410 Gone.

## Кроки
- [x] 1. docs/errors.md: каталог видів помилок (type, код, title, власні поля, гілка клієнта); errors_base_uri у Settings
- [x] 2. app/errors.py: Problem (extra="allow") і problem(); tests/test_problem.py — 2 passed
- [x] 3. Ієрархія AppError за каталогом; жодного HTTPException поза обробниками; успішні тести без правок
- [x] 4. X-Request-ID: зберегти присланий, інакше 12 hex; у відповіді, в instance і в кожному записі журналу
- [x] 5. Чотири обробники; 422 з errors (jsonable_encoder), 409 з власними полями, 503 з Retry-After при зупиненій базі;
      /boom → 500 без трасування в тілі, трасування в журналі з тим самим id
- [x] 6. responses з Problem у специфікації; еталон docs/openapi.json; тест несумісності (зникле поле, нове
      обов'язкове, змінений тип), перевірений навмисною поломкою
- [x] 7. Сумісна зміна у v1 + тест зі старими очікуваннями; дві несумісні зміни, яких не зроблено
- [x] 8. v2 для колод з несумісною зміною; v1 deprecated, Deprecation + Sunset; 410 з successor після дати;
      обидві версії — один сервіс; план виведення v1
- [x] 9. ruff, mypy, pytest; ponytail-review; report.md, explain.md, чистий клон, PROGRESS.md

## Вимоги до звіту (з методички)
- [x] Каталог видів помилок з гілкою клієнтського коду
- [x] Три відповіді повним текстом із заголовками: 422 з errors, 409 з власними полями, 503 з Retry-After
- [x] Перелік обробників; рядок журналу з id поруч із тим самим значенням у instance
- [x] Сумісна зміна у v1, текст тесту сумісності, дві несумісні зміни й версія, де вони з'являться
- [x] План виведення v1: дата, назва метрики, розбиття за клієнтами
- [x] pytest -q і перелік тестів шляху помилки з дефектом, який ловить кожен
- [x] Висновок: скільки форматів помилки було, де знайдено останній, яка перевірка його виявила

## Типові помилки
- application/json замість problem+json; числа в title; один код на все; try/except з 200; валідація без
  jsonable_encoder; трасування в тілі; тест 500 з raise_server_exceptions=True; логіка, продубльована у v1 і v2

## Результати
1. docs/errors.md: 14 видів, хвости без цифр, у кожного своя гілка клієнта; ERRORS_BASE_URI у Settings.
2. Problem (extra="allow") + problem(); tests/test_problem.py 2 passed; без extra="allow" — червоний (перевірено).
3. AppError (вид internal) і 12 нащадків (app/core/errors.py); validation — обробник RequestValidationError; grep HTTPException у app/ — лише імпорт у main для обробника.
4. X-Request-ID: probe-42 зберігається, без заголовка — 12 hex; рядок журналу доступу rid=probe-42.
5. Чотири обробники; /api/v1/decks/abc 422, /api/v1/nowhere 404, /boom 500 — усі problem+json; Traceback лише в
   журналі; зупинена база — 503 з Retry-After за 0.27 с (було 500 text/plain за 4.5 с).
6. Problem у responses (і 422 замість HTTPValidationError); еталон docs/openapi.json; тест несумісності;
   перейменування card_slots → 2 «поле зникло», після повернення зелений.
7. created_at у відповіді картки v1 (одне поле в схемі; старі тести без правок); тест OldClientCard (extra="ignore"); несумісні — у v2.
8. /api/v2/decks (limits, archived_at), v1 deprecated, Deprecation/Sunset/Link; V1_DECKS_SUNSET у минулому → 410
   з successor, v2 — 200; один DeckService.
9. Рев'ю: DB_DOWN звужено (інший OSError — 500). pytest 109 passed (23 у файлах ЛР6, з них 15 на шлях помилки);
   контракт 21/21. Звіт reports/lab06/report.md, explain — reports/lab06-explain.md.
