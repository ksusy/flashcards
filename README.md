# Flashcards

Сервіс карток для вивчення. Користувач (User: id, email, name) створює колоди (Deck: id, owner_id → User, title, description),
у колоді лежать картки (Card: id, deck_id → Deck, front, back). Кожна спроба відповісти на картку фіксується подією
(StudyAttempt: id, user_id → User, card_id → Card, correct, answered_at). Пізніше: генерація карток із тексту через чергу.

```
uv sync
uv run uvicorn app.main:app --port 8000
```
