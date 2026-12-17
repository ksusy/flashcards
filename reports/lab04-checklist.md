# ЛР4. Моделі даних, міграції Alembic і межі транзакції — чекліст

Відображення індивідуального завдання на предметну область (власна, з ЛР1):
- каталожна позиція з лічильником — **колода** (`decks.card_slots`: скільки карток ще можна додати);
- особа — **користувач** (`users`);
- подія — **спроба** (`attempts`: хто, яку картку, коли, з яким результатом; дата події `answered_at`);
  необов'язкова дата завершення — `decks.archived_at` (NULL — колода активна). Відхилення: спроба миттєва,
  дати завершення в неї немає за змістом (звіт, розділ 1).
- JSONB для довільних налаштувань — `decks.settings`; усі фільтри API — окремі колонки.

## Питання вхідного контролю
1. `Mapped[str]` → `VARCHAR NOT NULL`, `Mapped[str | None]` → `VARCHAR NULL`. Обов'язковість — анотація `| None`.
2. `flush()` надсилає SQL у відкриту транзакцію (рядок є, але бачить його лише ця транзакція);
   `commit()` фіксує транзакцію. Після `add(obj)` `obj.id` — `None`, число з'явиться після flush.
3. З'єднань не більше 10 (+ `max_overflow`); сесій — скільки завгодно: сесія бере з'єднання лише на час запиту до бази.
4. Інакше після `commit()` усі атрибути протерміновані, і читання під час серіалізації — лінивий запит
   поза контекстом async → `MissingGreenlet`.
5. Накочує всі ланки від поточної до голови; номер ланки — таблиця `alembic_version`.
6. Перейменування колонки (drop + add → дані зникають; виправити на `alter_column(new_column_name=)`);
   нова NOT NULL колонка в таблиці з рядками (додати nullable, заповнити `op.execute`, посилити);
   зміна типу без `USING`.
7. `lazy="select"`: 1 + 50 = 51 запит; `selectinload`: 2.

## Кроки
- [x] 1. docker-compose.yml з PostgreSQL і томом; DATABASE_URL через Settings; рушій один на процес; /healthz з `select 1`
- [x] 2. app/models: base + модуль на сутність; `| None` лише зі змістом; іменовані CheckConstraint, складений індекс,
      back_populates, lazy="raise"; mypy чистий; три+ таблиці в множині
- [x] 3. get_session (expire_on_commit=False, два менеджери), жодного commit() в app/api; 409 після add не лишає рядка (тест)
- [x] 4. alembic init -t async; env.py: target_metadata, URL з налаштувань, імпорт усіх моделей; перша міграція прочитана
- [x] 5. Чиста база: upgrade head, downgrade base, upgrade head; heads — одна голова; \dt; make migrate, make reset
- [x] 6. Друга міграція на базі з рядками: колонка nullable → UPDATE чистим SQL → NOT NULL; індекс під частий фільтр;
      EXPLAIN ANALYZE до/після
- [x] 7. Репозиторії на сесії; у app/api немає select( і commit(); тест репозиторію без HTTP; --durations=5
- [x] 8. scripts/seed.py ≥ 2000 рядків; N+1 у списку: лог SQL до/після, час; тест на кількість запитів;
      гонка на лічильнику: без блокування обидва 201, після — 201 і 409, лічильник 0
- [x] 9. ruff, mypy, pytest; ponytail-review; report.md, explain.md, чистий клон, PROGRESS.md

## Вимоги до звіту (з методички)
- [x] Гілка lab-04 з окремими комітами на моделі, міграції й шар доступу; є .env.example, docker-compose.yml, make migrate, make reset
- [x] Лістинги моделей; одне речення на кожну необов'язкову колонку
- [x] Відтворення на чистій базі: upgrade head на порожньому контейнері, heads з однією головою, \dt
- [x] Друга міграція з виправленою чернеткою: три кроки й пояснення порядку
- [x] N+1: фрагмент логу SQL до/після з кількістю запитів і часом відповіді; чому ця стратегія
- [x] EXPLAIN ANALYZE до/після індексу з часом виконання
- [x] Гонка: як запускали, що без блокування, який механізм, які коди після виправлення

## Типові помилки
- дата без `| None`, де значення ще немає; commit() в обробнику; забутий імпорт моделі в env.py (drop_table);
  create_all() у lifespan; upgrade head при старті застосунку; без expire_on_commit=False;
  joinedload на колекції з limit; фільтр по ключу JSONB

## Результати
1. docker-compose (postgres:17, том, порт 5440); DATABASE_URL у Settings; /healthz: 200 з базою, 503 без неї (db_up.txt).
2. app/models: 4 таблиці, `| None` лише в archived_at і idempotency_key; CHECK, складений індекс, lazy="raise"; mypy чистий.
3. get_session (expire_on_commit=False, scope="function"); grep select(/commit() в app/api — порожньо;
   test_conflict_after_insert_rolls_back.
4. Alembic async, env.py з Base.metadata і URL з налаштувань; перша чернетка: в upgrade() 4 create_table і жодного
   drop_table (drop_table лише в downgrade()).
5. Чистий контейнер: upgrade head, heads — одна голова, downgrade base, upgrade head, \dt — 4 таблиці + alembic_version;
   alembic check без змін; make migrate / make reset (clean_db.txt, make.txt). Чистий клон: uv sync + make run →
   200/201 (clean_clone.txt).
6. card_slots: nullable → UPDATE → NOT NULL на 120 колодах (усі 470); NOT NULL одним кроком → contains null values;
   EXPLAIN: Seq Scan 9,457 мс → Index Scan Backward 0,275 мс; count(*) для total лишається Seq Scan (explain_count.txt).
7. Репозиторії на сесії; grep select(/commit() в app/api — порожньо (grep_api.txt); тест репозиторію 0,05 с проти
   0,11 с подібного наскрізного, медіана наскрізних 0,03 с (durations.txt, medians.txt).
8. seed: 120 колод, 3600 карток, 36000 спроб. N+1: 53 → 3 SELECT, медіана 105,95 → 20,65 мс, тест ≤ 3 запитів.
   Гонка: 18/20 [201, 201] → 20/20 [201, 409], card_slots 0; тест двох сесій.
9. Рев'ю: id понад integer → 422 (було 500); паралельний повтор з ключем → та сама спроба (було 409 у 9/10).
   Тест відкоту перевіряє й card_slots. ruff/mypy чисті (lint.txt), pytest 56 passed. Звіт reports/lab04/report.md, explain — reports/lab04-explain.md.
