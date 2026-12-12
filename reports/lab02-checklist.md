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
- [ ] 1. Каталоги app/core, app/api, app/schemas, app/services, app/repositories; config на BaseSettings з
      обов'язковим полем; include_router з /api/v1; /health без префікса; в main.py немає @app.get
- [ ] 2. Схеми Deck: DeckBase/DeckCreate/DeckUpdate/DeckPublic; extra=forbid на вході, from_attributes на виході;
      межі на кожному полі; field_validator (нормалізація); model_validator(after); examples ≥2
- [ ] 3. Маршрути Deck: list (фільтр, limit/offset з межами), get, POST 201 + Location, PATCH exclude_unset, DELETE 204
- [ ] 4. deps.py: get_repo (yield/finally), current_user (401 без заголовка), Pagination; синоніми Annotated
- [ ] 5. Middleware X-Request-ID; lifespan з ресурсом; журнал порядку middleware → dep → handler → middleware
- [ ] 6. Card: схеми (Create, Public), ≥2 маршрути; захищений router з dependencies=[Depends(...)]
- [ ] 7. Тести ≥12 (httpx async, dependency_overrides), тест заборонених імпортів (зелений і червоний стан)
- [ ] 8. docs/openapi.json з minimum/maximum/maxLength; механічні перевірки
- [ ] 9. report.md, explain.md, чистий клон, PROGRESS.md

## Вимоги до звіту
- [ ] Титул, тема, варіант/предметна область, посилання на гілку lab-02 і запит на злиття
- [ ] Перелік маршрутів: метод, шлях, код успіху, вхідна схема, вихідна схема
- [ ] Текст схем головної сутності з коментарем до кожної межі
- [ ] Текст deps.py і фрагмент обробника до/після з підрахунком обов'язків
- [ ] Три протоколи: 201 + Location; 422 зі списком полів; PATCH одного поля з доказом збереження решти
- [ ] Вивід pytest -q; тест заборонених імпортів у двох станах
- [ ] Висновки

## Типові помилки
- одна модель на вхід і вихід; анотація dict/Any; model_dump без exclude_unset; limit без меж;
  валідація в обробнику; Settings()/репозиторій у тілі обробника; request.body() у middleware; HTTPException у services
