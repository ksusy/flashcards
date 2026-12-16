# Flashcards

Сервіс карток для вивчення. Користувач (User: id, email, role) створює колоди (Deck: id, owner_id → User, title,
description, ліміти на день, card_slots, archived_at), у колоді лежать картки (Card: id, deck_id → Deck, front, back).
Кожна спроба відповісти на картку фіксується подією (StudyAttempt: id, user_id → User, card_id → Card, correct,
response_ms, answered_at). Пізніше: генерація карток із тексту через чергу.

Потрібні uv, Docker і make. Друга команда піднімає PostgreSQL і Redis у docker, накочує міграції, запускає
робітника черги (генерація карток) і сервіс на :8000.

```
uv sync
make run
```

Документація: http://localhost:8000/docs. Панель (Grafana): http://localhost:3000 після `docker compose --profile obs up -d`.

## Змінні середовища (`.env`, зразок — `.env.example`)
| Змінна | Що це |
|---|---|
| APP_NAME | назва сервісу; обов'язкова |
| DATABASE_URL | `postgresql+asyncpg://...`; обов'язкова, без неї сервіс не стартує |
| JWT_SECRET | ключ підпису токенів, ≥ 32 символи; обов'язкова, `make` генерує сам |
| REDIS_URL | черга генерації й кеш статистики |
| METRICS_TOKEN | токен для /metrics; порожній — /metrics вимкнено |
| LOG_LEVEL | рівень журналу, INFO |

## Образ
`docker compose --profile app build`, потім `docker compose --profile app run --rm migrate`
і `docker compose --profile app up -d api worker` — API на :8080. Тег — хеш коміту: `TAG=$(git rev-parse --short HEAD)`.

## Публічне розгортання (безкоштовно, Render)
Render → New → Blueprint → цей репозиторій, гілка `lab-10`. [render.yaml](render.yaml) створює вебсервіс з
Dockerfile, PostgreSQL і Key Value (Redis) на безкоштовних планах; `JWT_SECRET` і `METRICS_TOKEN` генерує Render.
Міграції й робітник черги стартують у тому ж контейнері (окремий робітник на безкоштовному плані недоступний).
Безкоштовний сервіс засинає після 15 хв без запитів (перший запит — близько хвилини), база живе 30 днів.

## Якщо сервіс віддає 500
У тілі відповіді є `request_id` («Випадок <id>»). `docker compose logs api | grep <id>` дає всі записи цього
запиту; запис `unhandled_exception` рівня error містить трасування. Далі — [docs/runbook.md](docs/runbook.md).
