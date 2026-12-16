# ЛР10. Спостережність, образ і передача в експлуатацію

Гілка lab-10. Сирі виводи — reports/lab10/evidence/. Усі числа нижче з цих файлів.

## Приймальний перелік
| # | Пункт | Чим закрито |
|---|-------|-------------|
| 1 | Публічне посилання | **Не закрито**: потрібен акаунт хостингу (див. «Що лишилось»). Локально /docs 200, головний сценарій наживо пройдено (live.txt: реєстрація → колода → картка → спроба) |
| 2 | «Нова машина» | newmachine.txt: clone → build → migrate → up за README, 86 с, без питань |
| 3 | Чистий репозиторій | `.env.example` є; `git log --all --name-only` за .env/.sql/.dump — 0 (live.txt); без DATABASE_URL — ValidationError (image.txt) |
| 4 | Образ | Dockerfile: `python:3.14.0-slim-trixie`, `uv sync` окремим шаром до коду, uid 10001, `--host 0.0.0.0`; .dockerignore; `ls -a /app` без .git/.env/tests (image.txt) |
| 5 | Журнали JSON | structlog → stdout, timestamp UTC з Z, level, event, числа числами (три записи нижче) |
| 6 | Гігієна журналу | процесор `censor` на будь-якій глибині; тест `test_password_never_reaches_the_log`; наживо пароль у журналі — 0 входжень; рядок БД `app:***@db` |
| 7 | request_id | ланцюг нижче; чужий `gw-live-7` збережено |
| 8 | Необроблена помилка | problem+json з request_id без стеку, трасування в журналі рівня error (нижче) |
| 9 | Метрики | 4 сигнали, мітка `route` — шаблон, /metrics без токена 404, Prometheus target `up` |
| 10 | Перевірки стану | probes.txt, stop.txt |
| 11 | Схема й контракт | migrations.txt: downgrade -1 і upgrade head проходять; контракт — ЛР5–ЛР8 (тест дрейфу spec.json) |
| 12 | Надійність | `pytest -q`: 248 passed; вхід за токеном, чужий об'єкт 404 (тести з ЛР6); runbook: 3 записи й аварія |

## Три записи журналу
Подія предметної області:
```
{"attempt_id": 182040, "card_id": 17276, "correct": true, "response_ms": 2300, "event": "attempt_recorded", "request_id": "gw-live-7", "level": "info", "timestamp": "2026-12-16T20:10:39.722908Z"}
```
Завершення запиту:
```
{"method": "POST", "route": "/api/v1/attempts", "status": 201, "duration_ms": 49.7, "sql_count": 4, "event": "request_finished", "request_id": "gw-live-7", "level": "info", "timestamp": "2026-12-16T20:10:39.727286Z"}
```
Необроблена помилка (поле `exception` скорочено, повністю — live.txt):
```
{"request_id": "boom-1", "path": "/boom", "event": "unhandled_exception", "level": "error", "timestamp": "2026-12-16T20:11:41.184224Z", "exception": "Traceback (most recent call last): ... ZeroDivisionError: division by zero у тимчасовому маршруті"}
```
Клієнт отримав 500 `application/problem+json`, 207 байт, без стеку:
`{"type":".../problems/internal","title":"Внутрішня помилка","status":500,"detail":"Випадок boom-1","instance":"urn:flashcards:case:boom-1","request_id":"boom-1"}`

## Ланцюг request_id
Запит `POST /api/v1/attempts` із `X-Request-ID: gw-live-7` → відповідь `x-request-id: gw-live-7` → обидва записи
вище мають `"request_id": "gw-live-7"`. ContextVar встановлюється в проміжному обробнику, `reset` у `finally`.

## Метрики
| Метрика | Тип | Сигнал |
|---|---|---|
| http_requests_total{method,route,status} | counter | трафік, помилки (частка 5xx/4xx) |
| http_request_duration_seconds{method,route,outcome} | histogram | затримка, успішні й невдалі окремо |
| db_pool_checked_out | gauge | насиченість (пул 10 + 5) |

Межі гістограми: 5 мс … 10 с. Звичайний запит до колоди — 10–25 мс (51 запит: 50 у кошику ≤ 0,01 с, 51 ≤ 0,025 с),
вхід з Argon2 ~124 мс (ЛР6), генерація й повільні запити до 10 с; дрібніші кошики внизу, бо там основна маса.
Кардинальність: після 51 запиту з різними id — 0 рядків із сирим шляхом, усі з `route="/api/v1/decks/{deck_id}"`.
Знімок панелі (Grafana, `docker compose --profile obs up -d`, http://localhost:3000) — робить автор.

## /livez і /readyz при зупиненій базі (probes.txt)
- база працює: /livez 200 за 0,044 с, /readyz 200 за 0,018 с;
- база зупинена: /livez 200 за 0,013 с; /readyz 503 `{"checks":{"db":"down","redis":"ok"}}` за 1,015 с і 1,013 с
  (тайм-аут 1 с). Перший /readyz одразу після зупинки ще 200 — кеш перевірки 3 с;
- через 30 с: api `Up (healthy)`, `RestartCount=0`;
- після `start db` /readyz 200.

Коректна зупинка (stop.txt): `docker stop` під 10 паралельними клієнтами — 337 відповідей 200, жодного 5xx;
решта — помилки з'єднання після закриття сокета єдиного екземпляра. Знайдена й виправлена вада: uvicorn закриває
сокет до зупинки lifespan, тож пауза в lifespan нічого не давала, а без init контейнер завершувався кодом 137.
Тепер прапорець готовності знімається на SIGTERM, хвіст — `--timeout-lame-duck 2`, `init: true`; код 143.

## Образ (image.txt)
- Змінні: README, таблиця «Змінні середовища»; обов'язкові APP_NAME, DATABASE_URL, JWT_SECRET без дефолтів.
- .dockerignore: .git, .env, .venv, tests, reports, docs тощо — у `/app` лише app, migrations, alembic.ini, pyproject.toml, uv.lock.
- Повторна збірка після правки рядка: 2614 мс, шар `uv sync` — CACHED.
- Порожній DATABASE_URL: ValidationError з переліком полів; разом зі стартом контейнера 3663 мс (методичка: пів секунди
  на саму помилку; запуск docker на Windows сам по собі довший).
- `docker history | grep -ci secret`: 0.

## Висновок
- «Нова машина»: шлях через образ пройшов без збоїв за 86 с. Раніше в ЛР10 ламалось: `make up` падав у чистому клоні,
  бо compose вимагає JWT_SECRET для всіх сервісів, — виправлено залежністю `up: .env`.
- Публічна адреса: `render.yaml` (Render Blueprint, безкоштовні плани) готовий і перевірений локально тією самою
  командою запуску в образі; сам деплой потребує акаунта Render власника репозиторію.
- Підготовлена аварія (incident.txt): від `stop db` до останнього доказу 10,0 с — /livez 200, /readyz 503, запис
  `dependency_unavailable` рівня error, клієнт 503 з `incident-2` в `instance` і заголовку.
