# ЛР10. Спостережність, образ і передача в експлуатацію

- Репозиторій: <https://github.com/ksusy/flashcards>, гілка [lab-10](https://github.com/ksusy/flashcards/tree/lab-10).
- Публічна адреса сервісу: <https://flashcards-x8my.onrender.com>.

Сирі виводи — reports/lab10/evidence/. Усі числа нижче з цих файлів.

## 0. Мета, умови й технології

**Мета.** Довести сервіс до стану, у якому його можна передати в експлуатацію іншій людині: структурований журнал, наскрізний
ідентифікатор запиту, панель із чотирьох сигналів, дві перевірки стану, образ і публічна адреса.

**Вхід.** Працездатний сервіс після ЛР1–9 (ресурсна модель, схеми, міграції, автентифікація, формат помилки, документація,
тести, черга генерації). **Вихід.** Той самий API без змін шляхів і форматів відповідей плюс шар спостережності й пакування:
structlog, middleware `request_id` і метрик, `/metrics`, `/livez`, `/readyz`, lifespan із коректною зупинкою, Dockerfile,
`.dockerignore`, `.env.example`, README, `docs/runbook.md`, `render.yaml`.

**Технології.** Python 3.14 (образ), FastAPI/uvicorn, structlog (JSON у stdout), prometheus-client, Prometheus 3.5, Grafana 12.1,
SQLAlchemy 2 + asyncpg + Alembic, PostgreSQL 17, Redis 7, pydantic-settings (`SecretStr`, обов'язкові поля без дефолтів),
Docker/docker compose (профілі app і obs), uv, pytest, ruff, mypy, Render (Blueprint).

**Умова методички -> виконано -> доказ**
| Умова | Виконано | Доказ |
|---|---|---|
| Крок 1: кожен рядок виводу — JSON, timestamp ISO з Z, level, event, числа числами | так | demo.txt (14 рядків, `json.loads`), «Три записи журналу», screenshots/demo.png |
| Крок 2: маскування рекурсивне, пароль не в журналі, тест на витік | так | тест `test_password_never_reaches_the_log`, live.txt (0 входжень пароля й токена), рядок БД `app:***@db` |
| Крок 3: X-Request-ID з заголовка або новий, `reset` у finally, ідентифікатор у кожному записі, чужий зберігається | так | розділ «Ланцюг request_id», demo.txt (згенерований id у 1 записі, `gw-1` повернуто як є) |
| Крок 4: необроблена помилка — тіло <200 байтів з ідентифікатором, без стеку; трасування в журналі error | так | «Три записи журналу» (197 байтів), live.txt. Маршрут `/boom` тимчасовий, у коді його немає. Ідентифікатор у `detail`/`instance`, поля `request_id` у тілі немає: формат помилки ЛР6 |
| Крок 5: лічильник, гістограма, gauge пулу; шаблон маршруту; закритий `/metrics`; кардинальність | так | розділ «Метрики», demo.txt (`/decks/{deck_id}` 17 рядків, `/decks/1` 0, неіснуючі адреси лише `path="other"`, без токена 404) |
| Крок 5: панель p50/p99, запити/с, 5xx і 4xx, пул | так | grafana-dashboard.png, evidence/grafana.png |
| Крок 6: /livez без залежностей, /readyz із прапорцем, пінгом ≤1 с і кешем 3 с; 503 за ≤1,2 с | так | probes.txt (503 за 1,012 с), «/livez і /readyz» |
| Крок 6: без перезапуску контейнера; відновлення за ≤4 с; SIGTERM без 5xx | так | probes.txt (`RestartCount=0`, 3,6 с), stop.txt (337 відповідей 200, 5xx 0) |
| Крок 7: фіксована база, PYTHONUNBUFFERED, залежності окремим шаром, uid, `--host 0.0.0.0`, `.dockerignore` | так | розділ «Образ», image.txt |
| Крок 7: у `/app` немає .git, .env, tests; `docker history` — 0 | так | image.txt |
| Крок 7: порожній DATABASE_URL падає за 0,5 с | застереження | падає з ValidationError, але 3034 мс: лише `import` pydantic у контейнері на цій машині 1253 мс (image.txt) |
| Крок 7: повторна збірка <5 с із CACHED | так | image.txt: 2715 мс |
| Крок 8: тег із хешем коміту, міграції окремим кроком, README, runbook | так | README, `docs/runbook.md`, compose (сервіс `migrate`), TAG=хеш |
| Крок 8: публічна адреса, `/docs` за нею | так | <https://flashcards-x8my.onrender.com>; `/docs` 200, `/readyz` 200 (db ok, redis ok), головний сценарій пройдено на ній (розділ «Публічне розгортання», `live_render.txt`) |
| Крок 8: нова машина за README | так | newmachine.txt (86 с) |
| Крок 8: один запит — три ланки (заголовок, журнал, панель) | так | ланцюг request_id + grafana-dashboard.png |
| Крок 8: `git log --all --name-only` за .env/.sql/.dump — нічого | так | live.txt |
| Крок 8: підготовлена аварія | так | incident.txt (10,0 с), screenshots/incident.png |
| Інд. завдання, 12 пунктів | так | таблиця «Приймальний перелік» нижче |

**Вхідний контроль (коротко; повніше — reports/lab10-explain.md).**
1. Дані в тексті повідомлення — один рядок: фільтр і зведення потребують регулярних виразів, а правка тексту тихо ламає збережені запити й сповіщення.
2. Глобальна змінна спільна для всіх одночасних запитів і змішала б ідентифікатори; без `reset` у `finally` значення переживає запит у тому ж завданні.
3. Швидкі 5xx (миттєві відмови) тягнуть середнє вниз, тому гістограма з `outcome` і p99, а не середнє.
4. Counter лише зростає (запити), Gauge йде вгору й вниз; другого типу вимагає насиченість — зайняті з'єднання пулу.
5. Якщо `/livez` робить `SELECT 1`, усі три екземпляри провалять живість і перезапустяться разом, хоча процеси живі; база від цього не одужає.
6. Залежності не змінюються з кожною правкою коду: окремий шар раніше за код лишається в кеші (тут повторна збірка 2,7 с).
7. Кожна інструкція створює шар: значення залишається в попередньому шарі, його дістануть `docker history --no-trunc` або `docker save`.

## Приймальний перелік
| # | Пункт | Чим закрито |
|---|-------|-------------|
| 1 | Публічне посилання | Репозиторій https://github.com/ksusy/flashcards; сервіс: <https://flashcards-x8my.onrender.com> (Render, безкоштовний план). `/docs` 200, головний сценарій пройдено на цій адресі: реєстрація → вхід → колода → картка → спроба → статистика (`live_render.txt`); локально те саме в `live.txt` |
| 2 | «Нова машина» | newmachine.txt: clone → build → migrate → up за README, 86 с, без питань |
| 3 | Чистий репозиторій | `.env.example` є; `git log --all --name-only` за .env/.sql/.dump — 0 (live.txt); без DATABASE_URL — ValidationError (image.txt) |
| 4 | Образ | Dockerfile: `python:3.14.0-slim-trixie`, `uv sync` окремим шаром до коду, uid 10001, `--host 0.0.0.0`; .dockerignore; `ls -a /app` без .git/.env/tests (image.txt) |
| 5 | Журнали JSON | structlog → stdout, timestamp UTC з Z, level, event, числа числами (три записи нижче) |
| 6 | Гігієна журналу | процесор `censor` на будь-якій глибині; тест `test_password_never_reaches_the_log`; наживо пароль і виданий access-токен у журналі — 0 входжень; рядок БД `app:***@db` |
| 7 | request_id | ланцюг нижче; чужий `gw-live-7` збережено |
| 8 | Необроблена помилка | problem+json 197 байтів з ідентифікатором випадку в `detail` і `instance`, без стеку, трасування в журналі рівня error (нижче) |
| 9 | Метрики | 4 сигнали, мітка `path` — шаблон, /metrics без токена 404, Prometheus target `up` |
| 10 | Перевірки стану | probes.txt, stop.txt |
| 11 | Схема й контракт | migrations.txt: downgrade -1 і upgrade head проходять; дієслово `/generate` замінено на `/generations`; тест дрейфу spec.json |
| 12 | Надійність | `pytest -q`: 260 passed (checks.txt, повторний прогін; ruff і mypy чисті); вхід за токеном, чужий об'єкт 404 (тести з ЛР6); runbook: 3 записи й аварія |

## Три записи журналу
Подія предметної області:
```
{"attempt_id": 182041, "card_id": 17283, "correct": true, "response_ms": 2300, "event": "attempt_recorded", "request_id": "gw-live-7", "level": "info", "timestamp": "2026-12-17T00:10:02.824189Z"}
```
Завершення запиту:
```
{"method": "POST", "route": "/api/v1/attempts", "status": 201, "duration_ms": 72.1, "sql_count": 4, "event": "request_finished", "request_id": "gw-live-7", "level": "info", "timestamp": "2026-12-17T00:10:02.830035Z"}
```
Необроблена помилка (поле `exception` скорочено, повністю — live.txt):
```
{"request_id": "boom-1", "path": "/boom", "event": "unhandled_exception", "level": "error", "timestamp": "2026-12-17T00:10:37.373237Z", "exception": "Traceback (most recent call last): ... ZeroDivisionError: division by zero у тимчасовому маршруті"}
```
Клієнт отримав 500 `application/problem+json` без стеку; `curl -s /boom | wc -c` → **197** байтів
(ідентифікатор від сервера, 12 знаків). Як у методичці, ідентифікатор — у `detail` («Випадок …») і `instance`:
`{"type":".../problems/internal","title":"Внутрішня помилка","status":500,"detail":"Випадок boom-1","instance":"urn:flashcards:case:boom-1"}`

## Ланцюг request_id
Запит `POST /api/v1/attempts` із `X-Request-ID: gw-live-7` → відповідь `x-request-id: gw-live-7` → обидва записи
вище мають `"request_id": "gw-live-7"`; у вибірці `grep gw-live-7` — 2 записи, сторонніх 0. ContextVar
встановлюється в проміжному обробнику, `reset` у `finally`. Третя ланка — затримка цього запиту на панелі Grafana
(знімок панелі — розділ «Скріншоти»).

## Метрики
| Метрика | Тип | Сигнал |
|---|---|---|
| http_requests_total{method,path,status} | counter | трафік, помилки (частка 5xx/4xx) |
| http_request_duration_seconds{method,path,outcome} | histogram | затримка, успішні й невдалі окремо |
| db_pool_checked_out | gauge | насиченість (пул 10 + 5) |

Межі гістограми: 5 мс … 10 с. Звичайний запит до колоди — 10–25 мс (51 запит: 27 у кошику ≤ 0,01 с, 51 ≤ 0,025 с),
вхід з Argon2 ~120 мс (ЛР5), каскадне видалення ~0,5 с; 10 с — верхня межа, довше клієнт не чекає (тайм-аут httpx
за замовчуванням — 5 с). Дрібніші кошики внизу, бо там основна маса.
Кардинальність: після 51 запиту з різними id — 0 рядків із сирим шляхом, 19 рядків з `path="/api/v1/decks/{deck_id}"`.
Панель (Grafana, `docker compose --profile obs up -d`, http://localhost:3000, дашборд «Flashcards — чотири сигнали»)
після 200 с навантаження [load.py](evidence/load.py) — 6 клієнтів: списки колод, картки, відповіді, статистика й 5 %
запитів до чужих id (404):

![Панель Grafana: затримка, трафік, помилки, насиченість](evidence/grafana.png)

Що видно: p50 ≈ 25 мс і p99 ≈ 200 мс успішних запитів; трафік до ~19 запитів/с на `/api/v1/decks`; частка 4xx
4–5,5 % (це 404 на чужі id), лінії 5xx немає — жодної відповіді 5xx; пул зайнятий на 0–2 з'єднання з 15.

## /livez і /readyz при зупиненій базі (probes.txt)
- база працює: /livez 200 за 0,010 с, /readyz 200 за 0,024 с;
- база зупинена: /livez 200 за 0,008–0,010 с; /readyz 503 `{"checks":{"db":"down","redis":"ok"}}` за 1,013 с і
  1,011 с (тайм-аут 1 с; перевірки бази й Redis ідуть паралельно, тож межі не складаються). Перший /readyz одразу
  після зупинки ще 200 — кеш перевірки 3 с;
- через 30 с: api `Up (healthy)` — healthcheck на /livez не провалився, тож оркестратор не мав би причини
  перезапускати; `RestartCount=0`;
- після `docker start db` /readyz знову 200 через **3,6 с** (методичка: до 4 с).

Коректна зупинка (stop.txt): `docker stop` під 10 паралельними клієнтами — 337 відповідей 200, жодного 5xx;
решта — помилки з'єднання після закриття сокета єдиного екземпляра. Знайдена й виправлена вада: uvicorn закриває
сокет до зупинки lifespan, тож пауза в lifespan нічого не давала, а без init контейнер завершувався кодом 137.
Тепер прапорець готовності знімається на SIGTERM, хвіст — `--timeout-lame-duck 2`, `init: true`; код 143.

## Образ (image.txt)
- Змінні: README, таблиця «Змінні середовища»; обов'язкові APP_NAME, DATABASE_URL, JWT_SECRET без дефолтів.
- .dockerignore — повний зміст в image.txt; у `/app` лише app, migrations, alembic.ini, pyproject.toml, uv.lock.
- Повторна збірка після правки рядка (поточний Dockerfile): 2715 мс, шари до `COPY app` — CACHED.
- Порожній DATABASE_URL: ValidationError з переліком полів; від старту uvicorn у контейнері до виходу — 3034 мс.
  Пів секунди з методички тут недосяжні: сам `import app.core.config` (pydantic) у контейнері на цій машині (Docker
  Desktop, Windows) — 1253 мс, `uvicorn --help` — 1073 мс. Локально без змінної сервіс теж падає: значення більше
  не підтягуються з `.env.example` (тест `test_required_variable_has_no_silent_default`).
- `docker history | grep -ci secret`: 0.

## Висновок
- «Нова машина»: шлях через образ пройшов без збоїв за 86 с. Раніше в ЛР10 ламалось: `make up` падав у чистому клоні,
  бо compose вимагає JWT_SECRET для всіх сервісів, — виправлено залежністю `up: .env`.
- Публічна адреса: <https://flashcards-x8my.onrender.com> (Render Blueprint з `render.yaml`, безкоштовні плани). Перший запуск ламався на `sh -c "..."` у `dockerCommand` (код 127: Render не розбирає лапки); команду винесено в `start.sh`, після цього сервіс піднявся.
- Підготовлена аварія (incident.txt): від `stop db` до останнього доказу 10,0 с — /livez 200, /readyz 503, запис
  `dependency_unavailable` рівня error, клієнт 503 з `incident-2` в `instance` і заголовку.


## Публічне розгортання
Адреса: <https://flashcards-x8my.onrender.com>. Платформа Render, безкоштовні плани: вебсервіс з `Dockerfile`, PostgreSQL, Key Value (Redis); створено Blueprint-ом з
`render.yaml` (гілка `lab-10`). `JWT_SECRET` і `METRICS_TOKEN` згенерував Render, у репозиторії їх немає. Міграції й робітник
стартують у тому ж контейнері (`start.sh`): на безкоштовному плані немає pre-deploy й окремого робітника.

Перевірено 17.12.2026 з публічного інтернету (сирий вивід: [live_render.txt](evidence/live_render.txt)):

- `/livez` 200, `/readyz` 200 `{"status":"ok","checks":{"db":"ok","redis":"ok"}}`, `/docs` 200 (Swagger, 1.9.0);
- `/metrics` без токена 404 (метрики відкриті лише з `METRICS_TOKEN`);
- неіснуюча адреса: 404 `application/problem+json` із `x-request-id`; без токена `/api/v1/decks`: 401;
- сценарій: реєстрація 201 → вхід 200 → колода 201 (`location: /api/v1/decks/1`) → картка 201 → спроба 201 → `/stats` 200;
  порожня назва колоди: 422 у форматі Problem; токени й пароль у виводі замінено на `<токен>` і `<пароль>`.

Обмеження безкоштовного плану: сервіс засинає після 15 хв без запитів (перший запит повільний), база живе 30 днів.
Журнали сервісу й панель Render доступні лише власнику акаунта, тому в звіті їх знімків немає.

## Скріншоти
Зроблено на власному стеку (`docker compose -p w10lab`, API :8110, Grafana :3001, Prometheus :9091, образ `flashcards:w10`).

![Панель Grafana після ~80 с навантаження: затримка p50/p99, трафік за маршрутами, частка 4xx, пул БД](screenshots/grafana-dashboard.png)

Чотири сигнали на панелі; у трафіку мітки лише шаблонні (`/api/v1/decks/{deck_id}`), 5xx немає, пул зайнятий на 0–2 з 15.

![Prometheus: ціль flashcards UP](screenshots/prometheus-targets.png)

Prometheus збирає закритий `/metrics` із токеном (ціль `up`).

![Swagger UI /docs](screenshots/swagger-docs.png)

`/docs` відкривається (вимога про документацію за адресою; тут локально).

![Перевірка кроків 1, 3, 5, 6 методики](screenshots/demo.png)

JSON-журнал, ланцюг X-Request-ID (чужий `gw-1` збережено), кардинальність метрик, `/metrics` 404 без токена, /livez і /readyz, target `up`.

![Три записи журналу, ланцюг id, метрики, пароль у журналі](screenshots/live.png)

Живий прогін: три записи журналу, `gw-live-7`, 0 входжень пароля, кардинальність.

![ruff, mypy, pytest](screenshots/checks.png)

Лінтери чисті, 260 тестів пройдено.

![Перевірки стану при зупиненій базі](screenshots/probes.png)

/livez 200, /readyz 503 за ~1,01 с, `RestartCount=0`, відновлення 3,6 с.

![Коректна зупинка під навантаженням](screenshots/stop.png)

`docker stop` під 10 клієнтами: 337 відповідей 200, жодного 5xx, код 143.

![Образ: ls -a /app, uid, порожній DATABASE_URL, docker history, повторна збірка](screenshots/image.png)

Вміст образу, непривілейований користувач, падіння без змінної, 0 секретів в історії, збірка 2715 мс із CACHED.

![Підготовлена аварія](screenshots/incident.png)

Зупинка бази: /livez 200, /readyz 503, запис error, 503 з `incident-2`; 10,0 с.

![Нова машина](screenshots/newmachine.png)

Clone -> build -> migrate -> up за README, 86 с.

![Міграції downgrade/upgrade](screenshots/migrations.png)

`alembic downgrade -1` і `upgrade head` проходять.

### Публічний сервіс на Render

**Swagger UI за публічною адресою: `/docs`, 200**

![render docs](screenshots/render_docs.png)

**`/readyz`: база й Redis доступні**

![render readyz](screenshots/render_readyz.png)

**`/livez`**

![render livez](screenshots/render_livez.png)

**Головний сценарій і помилки на публічній адресі (живий вивід)**

![render scenario](screenshots/live_render.png)
