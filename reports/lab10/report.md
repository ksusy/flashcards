# ЛР10. Спостережність, образ і передача в експлуатацію

Гілка lab-10. Сирі виводи — reports/lab10/evidence/. Усі числа нижче з цих файлів.

## Приймальний перелік
| # | Пункт | Чим закрито |
|---|-------|-------------|
| 1 | Публічне посилання | Репозиторій https://github.com/ksusy/flashcards; деплой — `render.yaml` (Render, безкоштовно), адресу вписує власник після Apply. Локально /docs 200, головний сценарій наживо пройдено (live.txt: реєстрація → колода → картка → спроба) |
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
| 12 | Надійність | `pytest -q`: 250 passed; вхід за токеном, чужий об'єкт 404 (тести з ЛР6); runbook: 3 записи й аварія |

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
(знімок робить автор).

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
- Публічна адреса: `render.yaml` (Render Blueprint, безкоштовні плани) готовий і перевірений локально тією самою
  командою запуску в образі; сам деплой потребує акаунта Render власника репозиторію.
- Підготовлена аварія (incident.txt): від `stop db` до останнього доказу 10,0 с — /livez 200, /readyz 503, запис
  `dependency_unavailable` рівня error, клієнт 503 з `incident-2` в `instance` і заголовку.
