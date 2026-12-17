# ЛР2. Маршрути, схеми Pydantic і механізм залежностей — чекліст

Головна сутність: Deck (колода). Пов'язана: Card (картка). Поточний користувач — заглушка за заголовком `X-User-Id`
(справжній токен у ЛР5). Сховище в пам'яті процесу за інтерфейсом репозиторію.

## Питання вхідного контролю
1. `limit: int = 20` не в шаблоні шляху: звідки і що на `?limit=abc`? — з рядка запиту; 422.
2. П'ять джерел: шлях, рядок запиту, тіло, заголовок, залежність. Клієнт не контролює залежність.
3. `Field(min_length=1)` пропускає `"   "`: довжина 3. Виправлення: `str_strip_whitespace=True` у ConfigDict
   або `field_validator`, що робить `strip()`.
4. `field_validator` — одне поле; `model_validator(mode="after")` — узгодженість кількох полів. Для «дата повернення
   пізніше за дату видачі» — model_validator.
5. PATCH без `exclude_unset=True`: неподані поля прийдуть як None і затруть дані.
6. Небезпечні поля у вхідній схемі створення: `id` і власник (`owner_id`). id призначає сховище, власника дає
   залежність поточного користувача.
7. `status_code=204` + повернення словника: 204 не може мати тіла. Виправлення: `-> None` без return,
   або змінити код на 200 і повертати схему.

## Кроки
- [x] 1. Каталоги app/core, app/api, app/schemas, app/services, app/repositories; config на BaseSettings з
      обов'язковим полем (значення з оточення, .env або .env.example); include_router з /api/v1; /health без префікса; в main.py немає @app.get
- [x] 2. Схеми Deck: DeckBase/DeckCreate/DeckUpdate/DeckPublic; extra=forbid на вході, from_attributes на виході;
      межі на кожному полі; field_validator (нормалізація); model_validator(after); examples ≥2
- [x] 3. Маршрути Deck: list (фільтр, limit/offset з межами), get, POST 201 + Location, PATCH exclude_unset, DELETE 204
- [x] 4. deps.py: get_decks/get_cards (yield/finally), current_user (401 без заголовка), pagination; синоніми Annotated
- [x] 5. Проміжний обробник X-Process-Time; lifespan зі сховищем і сторожем; журнал порядку middleware → dep → handler → middleware
- [x] 6. Card: схеми (Create, Public), ≥2 маршрути; захищений маршрутизатор з dependencies=[Depends(...)]
- [x] 7. Тести ≥12 (httpx async, dependency_overrides), тест заборонених імпортів (зелений і червоний стан)
- [x] 8. docs/openapi.json з minimum/maximum/maxLength; механічні перевірки
- [x] 9. report.md, explain.md, чистий клон, PROGRESS.md

## Вимоги до звіту
- [x] Тема, варіант/предметна область, посилання на гілку lab-02 і запит на злиття #1 (титульну сторінку заповнюю в KSU Online)
- [x] Перелік маршрутів: метод, шлях, код успіху, вхідна схема, вихідна схема
- [x] Текст схем головної сутності з коментарем до кожної межі
- [x] Текст deps.py і фрагмент обробника до/після з підрахунком обов'язків
- [x] Три протоколи: 201 + Location; 422 зі списком полів; PATCH одного поля з доказом збереження решти
- [x] Вивід pytest -q; тест заборонених імпортів у двох станах
- [x] Висновки

## Типові помилки
- одна модель на вхід і вихід; анотація dict/Any; model_dump без exclude_unset; limit без меж;
  валідація в обробнику; Settings()/репозиторій у тілі обробника; request.body() у middleware; HTTPException у services

## Результати перевірок
1. `grep '@app\.' app/main.py` — лише middleware; без значення app_name ніде (оточення, .env, .env.example) —
   `ValidationError ... Field required`; з .env.example стартує (evidence/missing_env.txt).
2. ValidationError з трьома порушеннями одразу (evidence/schema_errors.txt).
3. POST 201 + Location, GET 200, PATCH одного поля, DELETE 204 без тіла, `?limit=0` → 422 з `["query","limit"]`
   (evidence/create_201.txt, patch_200.txt, delete_204_404.txt, bounds_422.txt; сирий curl -i з Content-Type).
4. Без X-User-Id → 401; get_store викликається один раз на запит (evidence/order_log.txt).
5. Порядок: middleware → get_store → current_user → handler → middleware → cleanup; lifespan start/stop по разу.
6. /admin: 401 / 403 / 204 (evidence/admin_router.txt); у docs/openapi.json теги system, decks, cards, admin і
   заголовок x-user-id у кожного маршруту /api/v1 (evidence/mechanical_checks.txt).
7. pytest: 25 passed; тест шарів червоний на `from fastapi import HTTPException` у services (evidence/pytest.txt).
8. docs/openapi.json збігається з живим /openapi.json; minimum 10, maximum 10, maxLength 9; механічні перевірки
   чисті (evidence/mechanical_checks.txt).
9. ruff, mypy (strict) — без помилок (evidence/checks.txt). Перегляд коду: PATCH з null → 500, виправлено на 422 + тест;
   картки видаленої колоди лишались доступними, виправлено каскадом + тест.
10. Чистий клон з GitHub: `uv sync`, `uv run uvicorn app.main:app --port 8001` → /health 200, POST /decks 201
    (evidence/clean_clone.txt).
11. Відомі обмеження ЛР2 (власник не перевіряється, коди відмов і null у OpenAPI, 204 з content-type) описано
    в report.md, розділ 7.
