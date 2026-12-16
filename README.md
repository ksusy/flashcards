# Flashcards

Сервіс карток для вивчення. Користувач (User: id, email, role) створює колоди (Deck: id, owner_id → User, title,
description, ліміти на день, card_slots, archived_at), у колоді лежать картки (Card: id, deck_id → Deck, front, back).
Кожна спроба відповісти на картку фіксується подією (StudyAttempt: id, user_id → User, card_id → Card, correct,
response_ms, answered_at). Пізніше: генерація карток із тексту через чергу.

Потрібні uv, Docker і make. Друга команда піднімає PostgreSQL і Redis у docker, накочує міграції, запускає
робітника черги (генерація карток) і сервіс на :8000. Без `LLM_API_KEY` у `.env` картки генерує заглушка.

```
uv sync
make run
```

Образ, compose з профілями `app`/`obs` і публічне розгортання: [docs/deploy.md](docs/deploy.md).
Що робити, коли щось зламалось: [docs/runbook.md](docs/runbook.md).
