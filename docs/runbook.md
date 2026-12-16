# Runbook

Журнали — рядки JSON у stdout (`docker compose logs api`). Шукати за `request_id` з відповіді клієнта.

## 1. /readyz → 503, `checks.db = "down"`
Ознака: клієнти отримують 503 `unavailable` з `request_id`, у журналі `dependency_unavailable` рівня error.
Дії: `docker compose ps db`; підняти `docker compose start db`. /readyz повертається до 200 за ≤ 4 с (кеш 3 с).
API не перезапускати: /livez лишається 200, процес живий.

## 2. Клієнт бачить 500 «Випадок <id>»
Дії: `docker compose logs api | grep '"request_id": "<id>"'` — запис `unhandled_exception` рівня error
містить трасування в полі `exception`. Клієнтові стек не віддається.

## 3. Генерація карток зависла в `queued`
Ознака: `GET /api/v1/jobs/{id}` довго `queued`. Дії: `docker compose ps worker redis`;
`docker compose logs worker | grep job_finished`. Перезапуск: `docker compose restart worker` —
задача з тим самим Idempotency-Key не дублюється.

## Підготовлена аварія (для захисту)
`docker compose stop db`, потім за 30 с показати: `/livez` 200, `/readyz` 503, запис error у журналі,
503 з `request_id` у клієнта. Повернути: `docker compose start db`.
