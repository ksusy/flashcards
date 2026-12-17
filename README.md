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

Робітник черги окремо (`make run` уже стартує його фоном): `make worker`, або в контейнері
`docker compose --profile worker up -d --build worker` (потрібен `.env`, його створює `make up`).
