# Розгортання

## Локально з образу
```
make up                                   # db, redis; створює .env з JWT_SECRET
docker compose --profile app build
docker compose --profile app run --rm migrate
docker compose --profile app up -d --wait api worker   # API на :8080
docker compose --profile obs up -d        # Prometheus :9090, Grafana :3000 (потрібен METRICS_TOKEN у .env)
```
Тег образу — хеш коміту: `TAG=$(git rev-parse --short HEAD) docker compose --profile app build`.

## Змінні середовища
| Змінна | Обов'язкова | Що це |
|---|---|---|
| APP_NAME | так | назва сервісу |
| DATABASE_URL | так | `postgresql+asyncpg://...` |
| JWT_SECRET | так | ≥ 32 символи, генерувати випадково |
| REDIS_URL | ні | черга й кеш, за замовчуванням localhost:6379 |
| METRICS_TOKEN | ні | порожній — /metrics вимкнено (404) |
| LLM_API_KEY | ні | порожній — генерація заглушкою |
| LOG_LEVEL | ні | INFO |

Без обов'язкової змінної процес не стартує й називає, якої бракує.

## Публічна адреса (робить власник акаунта)
Будь-який хостинг, що збирає Dockerfile (Render, Fly.io, Railway, VPS з Docker):
1. Створити керовані PostgreSQL і Redis, узяти їхні URL.
2. Сервіс із цього репозиторію, збірка з Dockerfile, порт 8000, health check — `/livez`, готовність — `/readyz`.
3. Задати змінні з таблиці (секрети — лише в налаштуваннях хостингу).
4. Перед стартом сервісу виконати `alembic upgrade head` (pre-deploy команда або разово).
5. Окремий процес-робітник із того самого образу: `dramatiq app.worker --processes 1 --threads 2`.
6. Перевірити: `https://<адреса>/docs`, `/readyz` → 200.
