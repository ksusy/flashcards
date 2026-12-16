# PROGRESS

## Статус
| ЛР | Гілка | Стан |
|----|-------|------|
| 1 | lab-01 | виконано, чекає захисту й merge |
| 2 | lab-02 | виконано, чекає захисту й merge |
| 3 | lab-03 | виконано, чекає захисту й merge |
| 4 | lab-04 | виконано, чекає захисту й merge |
| 5 | lab-05 | виконано, чекає захисту й merge |
| 6 | lab-06 | виконано, чекає захисту й merge |
| 7 | lab-07 | виконано, чекає захисту й merge |
| 8 | lab-08 | виконано, чекає захисту й merge |
| 9 | lab-09 | виконано, чекає захисту й merge |
| 10 | lab-10 | виконано, крім публічної адреси (потрібен акаунт); чекає захисту |

## ЛР1
- Що зупиняло: розкид /async 26 % у першій серії (фонові процеси на ноутбуці: інсталятор оновлення VS Code,
  браузери). Третя серія стабільна (0.3 %). Пункт закрито без підгонки, відкинуті серії лишились у measurements.
- Що лишилось тобі:
  - створити публічний GitHub-репозиторій і запушити гілки (remote зараз немає; push не робив);
  - посилання на репозиторій вписати в reports/lab01/report.md (рядок «Репозиторій»);
  - здати звіт у KSU Online.
- Скріншоти для звіту (за бажанням):
  - сторінка http://127.0.0.1:8000/docs з маршрутами /health, /sync, /async, /hash, /hash-thread;
  - термінал із `grep "Requests/sec"`-аналогом: `cat measurements/summary.txt`;
  - журнал uvicorn із рядками «event loop blocked» під навантаженням /hash.
- Дати комітів: розподілені від пт 11.12 23:00 (за твоїм проханням); дати в сирих виводах — реальні.

## ЛР2
- Що зупиняло: нічого. Рев'ю знайшло 500 на PATCH з явним null, виправлено.
- Що лишилось тобі: запит на злиття (PR) lab-02 → main на GitHub (потрібен remote); посилання в report.md.
- Скріншоти: /docs з групами system/decks/cards/admin; схема DeckCreate у /docs (межі полів, приклади).

## ЛР3
- Що зупиняло: нічого. Звірка таблиці з OpenAPI спершу дала 7 розбіжностей (422 для `{id}` у шляху) —
  виправлено таблицю. Рев'ю знайшло 500 на `created_after` без часової зони — тепер 422, тест.
- Гілка названа `lab-03` (правило репозиторію), у методичці — `lab-03-api-design`. Якщо викладач вимагає
  саме цю назву, перейменуй гілку перед push.
- Що лишилось тобі: PR lab-03 → main після push; посилання на гілку й коміт `7aa928b` у report.md уже є
  як хеш, URL з'явиться після публікації.
- Скріншоти: /docs з розгорнутим POST /attempts (заголовок Idempotency-Key, коди 201/401/404/409/422);
  GET /decks у /docs з параметрами sort, limit, offset; вивід `uv run python -m scripts.contract_check`.
- Далі: ЛР4 (PostgreSQL, Alembic, docker-compose, make migrate/reset).

## ЛР4
- Що зупиняло: нічого блокуючого.
  - На машині не було `make`: поставив через `winget install ezwinports.make`.
  - Порти 5432/5433 зайняті іншими проєктами, тому база в docker-compose слухає **5440** (змінюється `DB_PORT`).
  - Рев'ю знайшло 500 на id понад межу integer і 409 на паралельний повтор з Idempotency-Key. Обидва виправлено, є тести.
- Важливо: README тепер `uv sync` + `make run`; потрібні Docker і make. Тести вимагають запущеної бази (`make test`).
- Що лишилось тобі: push і PR lab-04 → main; посилання на гілку в report.md.
- Скріншоти:
  - `docker compose ps` з healthy db;
  - `\dt` у psql;
  - вивід `uv run python -m scripts.race 20` до/після — є в evidence, можна повторити наживо на захисті;
  - EXPLAIN ANALYZE з Index Scan.
- Далі: ЛР5 (автентифікація, ролі, JWT; JWT_SECRET без значення в .env.example — генерувати при першому запуску).

## ЛР5
- Що зупиняло: нічого.
  - Знайдено й виправлено три тихі помилки:
    - різний час входу (18 проти 159 мс) — додано хеш-пустушку;
    - пароль у тілі 422;
    - не було тесту на `role` у реєстрації.
  - Заглушка X-User-Id прибрана: міграція видаляє трьох користувачів-заглушок (і їхні колоди каскадом).
    `make seed` створює seed-ann/seed-bob з новим випадковим паролем і друкує його.
- Як стати admin: ролі ставляться поза API, напряму в базі:
  `docker compose exec db psql -U app -d flashcards -c "update users set role='admin' where email='...'"`.
- Що лишилось тобі: push і PR lab-05 → main.
- Скріншоти:
  - /docs з кнопкою Authorize і виконаним `GET /api/v1/auth/me` після входу;
  - вивід `uv run python -m scripts.login_timing`;
  - psql `select used_at is not null, revoked from refresh_tokens` після повтору refresh.
- Далі: ЛР6.

## ЛР6
- Що зупиняло: нічого.
  - Знайдено:
    - четвертий формат помилки (`text/plain` 500 при зупиненій базі, 4.5 с);
    - alembic у тестах вимикав логери застосунку;
    - у ЛР5 mypy не перевіряв `scripts/` — там була помилка типів (виправлено, тепер mypy гоняю по `app tests scripts migrations`).
  - Рев'ю: увесь `OSError` маскувався під 503 — звужено.
- Важливо: формат 422 змінився з `{"detail": [...]}` на problem+json з `errors` (суть роботи).
  `make run` тепер з `--log-config logging.json`.
- Що лишилось тобі: push і PR lab-06 → main.
- Скріншоти:
  - /docs: перекреслені маршрути v1 колод і відповіді помилок зі схемою Problem;
  - curl -si на /api/v1/decks/{id} із заголовками Deprecation/Sunset/Link;
  - рядок журналу з `rid=` поруч із тим самим id в `instance`.
- Далі: ЛР7.

## ЛР7
- Що зупиняло: нічого.
  - schemathesis знайшов 500 на `\u0000`, сурогатах і `NaN`, unix-час у `created_after` і розбіжності
    документа з поведінкою — виправлено.
  - Два ST202 лишено свідомо (перехресне правило полів), описано у звіті.
- Важливо:
  - еталон контракту тепер `spec.json` у корені (був `docs/openapi.json`);
  - вимірювальні маршрути ЛР1 (`/sync`, `/hash`…) працюють лише з `LAB1_ROUTES=true`. Для відтворення
    вимірів ЛР1: `LAB1_ROUTES=true uv run uvicorn app.main:app --port 8000`.
- Що лишилось тобі: push і PR lab-07 → main.
- Скріншоти:
  - /docs: розділи з описами в порядку `auth` → `decks_v2` → …, кнопка Authorize, названі приклади в
    `POST /api/v2/decks`;
  - вивід `uv run python scenario.py` у чистому проєкті споживача.
- Далі: ЛР8.

## ЛР8
- Що зупиняло: нічого.
  - Головна знахідка: справжній COMMIT `get_session` не перевіряв жоден тест (усі підміняли сесію) —
    додано тест із реальним з'єднанням.
  - Ще знайдено:
    - фільтри журналу спроб без тестів;
    - 500 на неочікувану відповідь словника;
    - послідовності PostgreSQL не відкочуються (id у тестах тепер з 1).
- Важливо:
  - тести поділено на `tests/unit|e2e|db`;
  - тестова база — `TEST_DATABASE_URL` (усталено `flashcards_test`), міграції — `flashcards_migr_test`;
  - `make test` = `pytest --cov` з порогом 95 %;
  - новий маршрут `GET /api/v1/cards/{id}/definition` (зовнішній словник, API 1.8.0).
- Що лишилось тобі: push і PR lab-08 → main.
- Скріншоти: вивід `make test` (196 passed, покриття); вивід `uv run python -m scripts.mutate_check`.
- Далі: ЛР9 (черга, Redis, воркер, генерація карток).

## ЛР9
- Що зупиняло: нічого блокуючого.
  - Знайдено: зовнішній ключ `attempts.card_id` без індексу — каскадне видалення колоди займало 541 мс
    (тепер 37 мс).
  - На Windows дочірні процеси Dramatiq переживають зупинку `dramatiq.exe`: зупиняти треба все дерево
    (у scratchpad — `stop_worker.ps1`).
- Важливо:
  - `make run` тепер піднімає PostgreSQL і Redis і запускає робітника фоном;
  - `make worker` — робітник окремо;
  - нові маршрути `/stats`, `/decks/{id}/generate` (202), `/jobs/{id}`; API 1.9.0.
- Що лишилось тобі: push і PR lab-09 → main.
- Скріншоти:
  - вивід `uv run python -m scripts.bench` до/після;
  - EXPLAIN до/після;
  - `GET /api/v1/jobs/{id}` у стані done.
- Далі: ЛР10.

## ЛР10
- Що зупиняло: контейнер після SIGTERM завершувався кодом 137; причина — uvicorn закриває сокет до lifespan, пауза
  в lifespan була марна, а PID 1 добивався SIGKILL. Виправлено: SIGTERM знімає готовність, lame duck 2 с, `init: true`.
- Що лишилось тобі:
  - публічна адреса: будь-який хостинг з Docker (Render, Fly.io, Railway): керовані PostgreSQL і Redis; сервіс з
    Dockerfile, порт 8000, health check `/livez`; змінні з README; pre-deploy `alembic upgrade head`; окремий
    процес-робітник `dramatiq app.worker --processes 1 --threads 2`; тег образу — хеш коміту. Посилання — у звіт, пункт 1;
  - знімок панелі Grafana: `docker compose --profile obs up -d`, http://localhost:3000, дашборд Flashcards
    (потрібен METRICS_TOKEN у .env; make його не генерує — вписати будь-який рядок);
  - здати звіт у KSU Online.
- Скріншоти: панель Grafana з чотирма сигналами; /docs за публічною адресою.
